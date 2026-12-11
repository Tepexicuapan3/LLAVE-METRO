"""SOLO PRUEBAS: crea las cuentas del personal para probar el trámite completo sin la app del celular.

    python manage.py datos_demo
    python manage.py codigo_totp 90002        ← el código de 6 dígitos cuando la pantalla lo pida

Personas FICTICIAS. El titular NO se crea: se registra solo en /registro (con el MISMO número de empleado que tiene en
SIFE, p. ej. 10002, para que SIFE acepte su certificado).
"""

import pyotp
from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from apps.auditoria.servicio import registrar
from apps.cuentas.models import Usuario
from apps.cuentas.roles import ADMIN, APROBADOR, AUDITOR, OFICIAL_EMISION, VERIFICADOR

CONTRASENA = "Pruebas-LLAVE-2026"
PERSONAL = [
    ("90001", "Ana", "López", ADMIN),
    ("90002", "Víctor", "Morales", VERIFICADOR),
    ("90003", "Alma", "Pineda", APROBADOR),  # otra persona: quien verifica no aprueba
    ("90004", "Elena", "Ramos", OFICIAL_EMISION),  # ventanilla: ni verifica ni aprueba ese expediente
    ("90005", "Óscar", "Ruiz", AUDITOR),
]


class Command(BaseCommand):
    help = "SOLO PRUEBAS: cuentas del personal (admin, verificador, aprobador, auditor) con TOTP ya configurado"

    def handle(self, *args, **options):
        if settings.LLAVE["ENTORNO"] != "PRUEBAS" or not settings.LLAVE["HERRAMIENTAS_PRUEBA"]:
            raise CommandError("datos_demo solo existe en una PC de desarrollo (LLAVE_ENTORNO=PRUEBAS y DJANGO_DEBUG=1)")
        self.stdout.write(f"\n{'Número':<8}{'Rol':<13}Nombre")
        for numero, nombre, apellido, rol in PERSONAL:
            u, creado = Usuario.objects.get_or_create(
                username=numero, defaults={"first_name": nombre, "apellido_paterno": apellido})
            if creado:
                u.set_password(CONTRASENA)
                u.totp_secreto, u.totp_confirmado = pyotp.random_base32(), True
                u.save()
                registrar("usuario.alta_personal", actor="sistema:datos_demo", objeto=u, datos={"roles": [rol]})
            u.groups.set(Group.objects.filter(name=rol))
            self.stdout.write(f"{numero:<8}{rol:<13}{nombre} {apellido}{'' if creado else '  (ya existía)'}")
        self.stdout.write(self.style.SUCCESS(
            f"\nContraseña de todas: {CONTRASENA}\n"
            "Código TOTP sin celular:  python manage.py codigo_totp <número>\n"
            "El titular se registra solo en http://localhost:5175/registro"))
