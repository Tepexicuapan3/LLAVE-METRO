"""Reglas de cuentas: registro del titular, bloqueo temporal y asignación de roles del personal."""

import re
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.auditoria.servicio import ip_de, registrar

from .models import Consentimiento, Usuario
from .roles import PERSONAL, ROLES, TITULAR, conflicto, roles_de

MAX_INTENTOS = 5
BLOQUEO = timedelta(minutes=15)

RE_NUMERO = re.compile(r"^[A-Za-z0-9-]{1,20}$")
# 4 letras, fecha AAMMDD, sexo (H/M/X), entidad (2), 3 consonantes internas, homoclave y dígito verificador
RE_CURP = re.compile(r"^[A-Z]{4}\d{6}[HMX][A-Z]{5}[A-Z0-9]\d$")
RE_TELEFONO = re.compile(r"^\+?\d{10,15}$")


class ErrorCuenta(Exception):
    def __init__(self, mensaje: str, codigo: int = 409):
        super().__init__(mensaje)
        self.codigo = codigo


# ============================================================================================ registro

@transaction.atomic
def registrar_titular(*, numero_empleado: str, curp: str, nombre: str, apellido_paterno: str, apellido_materno: str,
                      correo: str, telefono: str, contrasena: str, request=None) -> Usuario:
    """Alta de un titular. La identidad NO queda validada: eso lo hace el verificador en persona (fase 6).

    Si alguien registra el número de otra persona, la persona real lo reporta al verificador, que rechaza ese
    expediente y libera el número (fase 3). Por eso el mensaje de duplicado lo dice.
    """
    if Usuario.objects.filter(username__iexact=numero_empleado).exists():
        raise ErrorCuenta("Ese número de empleado ya tiene cuenta. Si no la creaste tú, acude con el verificador")
    if Usuario.objects.filter(curp=curp).exists():
        raise ErrorCuenta("Esa CURP ya tiene cuenta. Si no la creaste tú, acude con el verificador")
    u = Usuario(username=numero_empleado, curp=curp, first_name=nombre, apellido_paterno=apellido_paterno,
                apellido_materno=apellido_materno, email=correo, telefono=telefono)
    u.set_password(contrasena)
    u.save()
    u.groups.set(Group.objects.filter(name=TITULAR))
    Consentimiento.objects.create(usuario=u, documento=Consentimiento.Documento.AVISO_PRIVACIDAD,
                                  version=settings.LLAVE["AVISO_VERSION"], ip=ip_de(request))
    registrar("usuario.registro", actor=f"usuario:{u.username}", objeto=u, request=request,
              datos={"roles": [TITULAR], "aviso_version": settings.LLAVE["AVISO_VERSION"]})
    from apps.expedientes.servicio import abrir  # aquí: expedientes ya depende de cuentas
    abrir(u, request)
    return u


# ============================================================================================ bloqueo

def bloqueada(u: Usuario) -> bool:
    return bool(u.bloqueado_hasta and u.bloqueado_hasta > timezone.now())


def registrar_fallo(u: Usuario, request=None):
    """Cuenta un intento fallido y, al llegar al máximo, bloquea la cuenta un rato (no para siempre: así nadie puede
    dejar fuera a otra persona con solo saber su número de empleado)."""
    cuenta = Usuario.objects.filter(pk=u.pk)
    cuenta.update(intentos_fallidos=F("intentos_fallidos") + 1)
    hasta = timezone.now() + BLOQUEO
    if cuenta.filter(intentos_fallidos__gte=MAX_INTENTOS).update(intentos_fallidos=0, bloqueado_hasta=hasta):
        registrar("acceso.bloqueado", actor="sistema", objeto=u, request=request, datos={"hasta": hasta.isoformat()})


def registrar_acceso(u: Usuario):
    Usuario.objects.filter(pk=u.pk).update(last_login=timezone.now(), intentos_fallidos=0, bloqueado_hasta=None)


# ============================================================================================ roles

@transaction.atomic
def asignar_roles_personal(u: Usuario, roles_personal: list[str], actor: Usuario, request=None) -> list[str]:
    """Deja al usuario con EXACTAMENTE esos roles de personal. TITULAR no se toca desde aquí."""
    pedidos = set(roles_personal)
    desconocidos = pedidos - set(ROLES)
    if desconocidos:
        raise ErrorCuenta(f"Roles desconocidos: {', '.join(sorted(desconocidos))}", 400)
    if TITULAR in pedidos:
        raise ErrorCuenta("TITULAR no se asigna: lo tiene quien se registra", 400)
    if u.pk == actor.pk:
        raise ErrorCuenta("No puedes cambiar tus propios roles", 403)
    if not u.is_active:
        raise ErrorCuenta("La cuenta está desactivada")
    par = conflicto(pedidos)
    if par:
        raise ErrorCuenta(f"Una misma persona no puede tener {' y '.join(sorted(par))}", 400)
    antes = roles_de(u)
    conservados = set(antes) - PERSONAL
    u.groups.set(Group.objects.filter(name__in=conservados | pedidos))
    despues = roles_de(u)
    if antes != despues:
        registrar("usuario.roles", actor=f"usuario:{actor.username}", objeto=u, request=request,
                  datos={"antes": antes, "despues": despues})
    return despues
