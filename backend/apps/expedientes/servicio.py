"""Máquina de estados del expediente. TODA transición pasa por `transicionar`, que aplica la tabla REGLAS.

    REGISTRADO ──enviar──► EN_REVISION ──validar_identidad──► IDENTIDAD_VALIDADA ──aprobar──► APROBADO
         ▲                   │    │                                │    │                       │ emitir (fase 6)
         └─enviar── PENDIENTE_DE_CORRECCION ◄─pedir_correccion─────┘    │                       ▼
                             │                                          │              CERTIFICADO_EMITIDO
                             └──────rechazar──► RECHAZADO ◄──rechazar───┘                       │ revocar
                                                                                                ▼
                                                                                    CERTIFICADO_REVOCADO

Lo que no está en REGLAS no se puede hacer. Además:
- Nadie actúa como personal sobre su PROPIO expediente.
- Quien validó la identidad no puede aprobar la emisión (dos personas distintas).
"""

import secrets
from dataclasses import dataclass

from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction

from apps.auditoria.servicio import ip_de, registrar
from apps.cuentas.models import Usuario
from apps.cuentas.roles import APROBADOR, TITULAR, VERIFICADOR, tiene_rol

from .models import EDITABLES, FINALES, Estado, EventoExpediente, Expediente

E = Estado

# Quién puede disparar una regla además de los roles de personal
PROPIO_TITULAR = "propio_titular"
SISTEMA = "sistema"

# Identificaciones que el verificador acepta en persona (no se guarda su número: minimización)
IDENTIFICACIONES = {"INE", "PASAPORTE", "CEDULA_PROFESIONAL", "CARTILLA_MILITAR"}


@dataclass(frozen=True)
class Regla:
    accion: str
    desde: str
    hacia: str
    quien: frozenset
    motivo: bool = False


REGLAS = [
    Regla("enviar", E.REGISTRADO, E.EN_REVISION, frozenset({PROPIO_TITULAR})),
    Regla("enviar", E.PENDIENTE_DE_CORRECCION, E.EN_REVISION, frozenset({PROPIO_TITULAR})),
    Regla("validar_identidad", E.EN_REVISION, E.IDENTIDAD_VALIDADA, frozenset({VERIFICADOR})),
    Regla("pedir_correccion", E.EN_REVISION, E.PENDIENTE_DE_CORRECCION, frozenset({VERIFICADOR}), motivo=True),
    Regla("pedir_correccion", E.IDENTIDAD_VALIDADA, E.PENDIENTE_DE_CORRECCION, frozenset({APROBADOR}), motivo=True),
    Regla("rechazar", E.EN_REVISION, E.RECHAZADO, frozenset({VERIFICADOR}), motivo=True),
    Regla("rechazar", E.IDENTIDAD_VALIDADA, E.RECHAZADO, frozenset({APROBADOR}), motivo=True),
    Regla("aprobar", E.IDENTIDAD_VALIDADA, E.APROBADO, frozenset({APROBADOR})),
    Regla("emitir", E.APROBADO, E.CERTIFICADO_EMITIDO, frozenset({SISTEMA})),
    Regla("revocar", E.CERTIFICADO_EMITIDO, E.CERTIFICADO_REVOCADO, frozenset({APROBADOR, SISTEMA}), motivo=True),
]

ACCIONES = sorted({r.accion for r in REGLAS})


class ErrorExpediente(Exception):
    def __init__(self, mensaje: str, codigo: int = 409):
        super().__init__(mensaje)
        self.codigo = codigo


def regla_para(accion: str, estado: str) -> Regla | None:
    return next((r for r in REGLAS if r.accion == accion and r.desde == estado), None)


def puede(regla: Regla, exp: Expediente, actor: Usuario | None) -> bool:
    if actor is None:
        return SISTEMA in regla.quien
    if PROPIO_TITULAR in regla.quien and actor.pk == exp.titular_id:
        return True
    roles_personal = regla.quien - {PROPIO_TITULAR, SISTEMA}
    return bool(roles_personal) and actor.pk != exp.titular_id and tiene_rol(actor, *roles_personal)


def acciones_disponibles(exp: Expediente, actor: Usuario | None) -> list[str]:
    """Para que el portal muestre solo los botones que el servidor va a aceptar."""
    disponibles = []
    for r in REGLAS:
        if r.desde == exp.estado and puede(r, exp, actor):
            if r.accion == "aprobar" and actor is not None and exp.verificador_id == actor.pk:
                continue
            disponibles.append(r.accion)
    return disponibles


# ============================================================================================ transiciones

@transaction.atomic
def transicionar(exp: Expediente, accion: str, actor: Usuario | None, *, motivo: str = "", datos: dict | None = None,
                 request=None) -> Expediente:
    exp = Expediente.objects.select_for_update().select_related("titular").get(pk=exp.pk)
    regla = regla_para(accion, exp.estado)
    if regla is None:
        raise ErrorExpediente(f"No se puede «{accion}» un expediente en {exp.estado}")
    if not puede(regla, exp, actor):
        if actor is not None and actor.pk == exp.titular_id and PROPIO_TITULAR not in regla.quien:
            raise ErrorExpediente("No puedes resolver tu propio expediente", 403)
        raise ErrorExpediente("No tienes permiso para esta acción", 403)
    motivo = (motivo or "").strip()
    if regla.motivo and len(motivo) < 10:
        raise ErrorExpediente("Escribe el motivo (al menos 10 caracteres): el titular lo va a leer", 400)
    datos = dict(datos or {})

    if accion == "validar_identidad":
        datos = _revisar_validacion(datos)
        exp.verificador = actor
    elif accion == "aprobar":
        if exp.verificador_id == actor.pk:
            raise ErrorExpediente("Validaste la identidad de este titular: la emisión la aprueba otra persona", 403)
        exp.aprobador = actor
    elif accion == "pedir_correccion":
        exp.verificador, exp.aprobador = None, None  # al volver, se valida de nuevo y por quien toque
    elif accion == "rechazar" and datos.get("suplantacion"):
        datos = {"suplantacion": True, **_liberar_identificadores(exp.titular, actor, request)}

    anterior = exp.estado
    exp.estado = regla.hacia
    if regla.motivo:
        exp.motivo = motivo
    elif accion == "enviar":
        exp.motivo = ""
    exp.save()
    EventoExpediente.objects.create(expediente=exp, accion=accion, de=anterior, a=exp.estado, actor=actor,
                                    motivo=motivo, datos=datos, ip=ip_de(request))
    registrar(f"expediente.{accion}", actor=f"usuario:{actor.username}" if actor else "sistema", objeto=exp,
              request=request, datos={"de": anterior, "a": exp.estado, "titular": exp.titular.username})
    return exp


def _revisar_validacion(datos: dict) -> dict:
    """Lo que el verificador declara haber revisado en persona. No se guarda el número de la identificación."""
    identificacion = str(datos.get("identificacion", "")).upper()
    if identificacion not in IDENTIFICACIONES:
        raise ErrorExpediente(f"Identificación no admitida. Opciones: {', '.join(sorted(IDENTIFICACIONES))}", 400)
    faltan = [c for c in ("vigente", "coincide_foto", "coincide_datos") if datos.get(c) is not True]
    if faltan:
        raise ErrorExpediente("Para validar, la identificación debe estar vigente y coincidir la foto y los datos. "
                              "Si algo no coincide, pide corrección o rechaza", 400)
    return {"identificacion": identificacion, "vigente": True, "coincide_foto": True, "coincide_datos": True,
            "metodo": "PRESENCIAL"}


def _liberar_identificadores(u: Usuario, actor: Usuario, request) -> dict:
    """Suplantación: la cuenta se desactiva y el número de empleado y la CURP quedan libres para la persona real.
    Los valores originales quedan en el evento y en la bitácora."""
    original = {"numero_original": u.username, "curp_original": u.curp}
    u.username = f"{u.username}~{secrets.token_hex(4)}"[:150]
    u.curp = None
    u.is_active = False
    u.save(update_fields=["username", "curp", "is_active"])
    registrar("usuario.suplantacion", actor=f"usuario:{actor.username}", objeto=u, request=request, datos=original)
    return original


# ============================================================================================ emisión

def solicitar_certificado(u: Usuario, csr_pem: str, contrasena: str, request=None):
    """El titular manda la CSR que generó SU navegador (la llave privada nunca llega aquí).

    Exige volver a escribir la contraseña de la cuenta: una sesión olvidada abierta no basta para que otro pida un
    certificado a nombre del titular. Los fallos cuentan para el bloqueo de la cuenta.

    La contraseña se revisa FUERA de la transacción de emisión: si fallara dentro, el rollback borraría el contador
    de intentos y la bitácora, y el bloqueo nunca llegaría.
    """
    from apps.cuentas.servicios import bloqueada, registrar_fallo

    if bloqueada(u):
        raise ErrorExpediente("Demasiados intentos fallidos: espera 15 minutos", 401)
    if not u.check_password(contrasena or ""):
        registrar_fallo(u, request)
        registrar("certificado.solicitud_rechazada", objeto=u, request=request, datos={"paso": "contrasena"})
        raise ErrorExpediente("La contraseña de tu cuenta no es correcta", 401)
    return _emitir_para_expediente(u, csr_pem, request)


@transaction.atomic
def _emitir_para_expediente(u: Usuario, csr_pem: str, request=None):
    from apps.pki import servicio as pki

    exp = Expediente.objects.select_for_update().filter(titular=u, estado=E.APROBADO).first()
    if exp is None:
        raise ErrorExpediente("Tu trámite debe estar APROBADO para obtener tu certificado")
    try:
        cert = pki.emitir(csr_pem, u, actor=f"usuario:{u.username}", expediente=exp, request=request)
    except pki.ErrorPki as e:
        raise ErrorExpediente(e.mensaje, e.estado) from e
    transicionar(exp, "emitir", None, datos={"serie": cert.serie, "huella": cert.huella_sha256}, request=request)
    return cert


# ============================================================================================ titular

def abierto_de(u: Usuario) -> Expediente | None:
    return Expediente.objects.filter(titular=u).exclude(estado__in=FINALES).first()


@transaction.atomic
def abrir(u: Usuario, request=None) -> Expediente:
    """Abre el trámite. Se llama al registrarse; el personal (o quien fue rechazado) lo abre desde su inicio."""
    if abierto_de(u):
        raise ErrorExpediente("Ya tienes un trámite abierto")
    try:
        with transaction.atomic():
            exp = Expediente.objects.create(titular=u)
    except IntegrityError as e:  # dos peticiones a la vez: la restricción de la base decide
        raise ErrorExpediente("Ya tienes un trámite abierto") from e
    u.groups.add(*Group.objects.filter(name=TITULAR))
    EventoExpediente.objects.create(expediente=exp, accion="abrir", de="", a=exp.estado, actor=u, ip=ip_de(request))
    registrar("expediente.abrir", actor=f"usuario:{u.username}", objeto=exp, request=request)
    return exp


CAMPOS_EDITABLES = ("first_name", "apellido_paterno", "apellido_materno", "curp", "email", "telefono")


def datos_editables(u: Usuario) -> bool:
    exp = abierto_de(u)
    return exp is None or exp.estado in EDITABLES


@transaction.atomic
def actualizar_datos(u: Usuario, cambios: dict, request=None) -> Usuario:
    if not datos_editables(u):
        raise ErrorExpediente("Tus datos ya están en revisión o aprobados: si hay un error, pide al verificador que "
                              "te solicite una corrección")
    cambios = {k: v for k, v in cambios.items() if k in CAMPOS_EDITABLES}
    if "curp" in cambios and Usuario.objects.filter(curp=cambios["curp"]).exclude(pk=u.pk).exists():
        raise ErrorExpediente("Esa CURP ya tiene cuenta. Si no la creaste tú, acude con el verificador")
    antes = {k: getattr(u, k) for k in cambios}
    for k, v in cambios.items():
        setattr(u, k, v)
    u.save(update_fields=list(cambios) or None)
    distintos = [k for k in cambios if antes[k] != cambios[k]]
    if distintos:
        registrar("usuario.datos", objeto=u, request=request, datos={"campos": distintos})
    return u
