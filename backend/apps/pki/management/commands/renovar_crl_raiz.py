"""La CRL de la raíz vale un año. Renovarla requiere la contraseña de la raíz (fuera de línea).

    python manage.py renovar_crl_raiz
"""

import getpass

from django.core.management.base import BaseCommand, CommandError

from apps.auditoria.servicio import registrar
from apps.pki import servicio
from apps.pki.autoridad import ErrorPki, renovar_crl_raiz


class Command(BaseCommand):
    help = "Vuelve a firmar la CRL de la raíz (vale un año)"

    def add_arguments(self, parser):
        parser.add_argument("--clave-raiz", help="Solo para scripts de PRUEBAS")

    def handle(self, *args, **o):
        clave = o["clave_raiz"] or getpass.getpass("Contraseña de la RAÍZ: ")
        try:
            vence = renovar_crl_raiz(servicio.carpeta(), clave)
        except ErrorPki as e:
            raise CommandError(e.mensaje) from e
        registrar("ac.crl_raiz_renovada", actor="sistema:terminal", objeto_tipo="pki.ac", objeto_id="raiz",
                  datos={"vence": vence.isoformat()})
        self.stdout.write(self.style.SUCCESS(f"CRL de la raíz renovada; vence el {vence:%Y-%m-%d}"))
