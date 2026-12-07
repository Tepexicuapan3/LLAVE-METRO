"""Alta del personal desde la terminal. Sirve sobre todo para el PRIMER administrador: después, los roles se asignan
desde el panel (PUT /api/cuentas/personal/{numero}/roles/).

    python manage.py crear_personal 90001 --nombre "Ana" --apellido-paterno "López" --roles ADMIN

Pide la contraseña sin mostrarla. El TOTP se da de alta en el primer inicio de sesión.
"""

import getpass

from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.auditoria.servicio import registrar
from apps.cuentas.models import Usuario
from apps.cuentas.roles import PERSONAL, conflicto, roles_de


class Command(BaseCommand):
    help = "Crea (o actualiza los roles de) una cuenta del personal"

    def add_arguments(self, parser):
        parser.add_argument("numero_empleado")
        parser.add_argument("--nombre", default="")
        parser.add_argument("--apellido-paterno", default="")
        parser.add_argument("--apellido-materno", default="")
        parser.add_argument("--correo", default="")
        parser.add_argument("--roles", required=True, help=f"Separados por coma: {', '.join(sorted(PERSONAL))}")
        parser.add_argument("--contrasena", help="Solo para scripts de PRUEBAS; sin ella se pide en la terminal")

    @transaction.atomic
    def handle(self, *args, **o):
        roles = {r.strip().upper() for r in o["roles"].split(",") if r.strip()}
        if not roles or roles - PERSONAL:
            raise CommandError(f"Roles válidos: {', '.join(sorted(PERSONAL))}")
        par = conflicto(roles)
        if par:
            raise CommandError(f"Una misma persona no puede tener {' y '.join(sorted(par))}")

        u = Usuario.objects.filter(username=o["numero_empleado"]).first()
        nueva = u is None
        if nueva:
            u = Usuario(username=o["numero_empleado"], first_name=o["nombre"], apellido_paterno=o["apellido_paterno"],
                        apellido_materno=o["apellido_materno"], email=o["correo"])
            contrasena = o["contrasena"] or self._pedir()
            try:
                validate_password(contrasena, u)
            except ValidationError as e:
                raise CommandError(" ".join(e.messages)) from e
            u.set_password(contrasena)
            u.save()
        antes = roles_de(u)
        actuales = set(antes) - PERSONAL
        if conflicto(actuales | roles):
            raise CommandError("La combinación de roles no está permitida")
        u.groups.set(Group.objects.filter(name__in=actuales | roles))
        registrar("usuario.alta_personal" if nueva else "usuario.roles", actor="sistema:terminal", objeto=u,
                  datos={"antes": antes, "despues": roles_de(u)})
        self.stdout.write(self.style.SUCCESS(
            f"{'Creada' if nueva else 'Actualizada'} la cuenta {u.username} con roles {', '.join(roles_de(u))}. "
            "El TOTP se configura en su primer inicio de sesión."))

    def _pedir(self) -> str:
        c = getpass.getpass("Contraseña: ")
        if c != getpass.getpass("Repítela: "):
            raise CommandError("Las contraseñas no coinciden")
        return c
