"""SOLO PRUEBAS: muestra el código TOTP vigente de una cuenta (sustituye a la app autenticadora del celular).

    python manage.py codigo_totp 90002
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.cuentas.models import Usuario


class Command(BaseCommand):
    help = "SOLO PRUEBAS: muestra el código TOTP vigente de una cuenta"

    def add_arguments(self, parser):
        parser.add_argument("numero_empleado")

    def handle(self, *args, numero_empleado, **options):
        if settings.LLAVE["ENTORNO"] != "PRUEBAS" or not settings.LLAVE["HERRAMIENTAS_PRUEBA"]:
            raise CommandError("codigo_totp solo existe en una PC de desarrollo (LLAVE_ENTORNO=PRUEBAS y DJANGO_DEBUG=1)")
        import pyotp

        u = Usuario.objects.filter(username=numero_empleado).first()
        if u is None:
            raise CommandError(f"No existe la cuenta {numero_empleado}")
        if not u.totp_secreto:
            raise CommandError("La cuenta no tiene TOTP: inicia sesión una vez para darlo de alta, o corre datos_demo")
        self.stdout.write(pyotp.TOTP(u.totp_secreto).now())
