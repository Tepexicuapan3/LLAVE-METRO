"""SOLO PRUEBAS: emite un certificado a un usuario existente desde una CSR, sin pasar por el expediente.
Sirve para probar la AC con OpenSSL antes de que existan las fases 5 y 6.

    openssl req -new -newkey rsa:2048 -keyout prueba.key -out prueba.csr -subj "/CN=ignorado"
    python manage.py emitir_laboratorio 10002 --csr prueba.csr --salida prueba.cer
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.cuentas.models import Usuario
from apps.pki import servicio
from apps.pki.autoridad import ErrorPki


class Command(BaseCommand):
    help = "PRUEBAS: emite un certificado desde una CSR a un usuario existente"

    def add_arguments(self, parser):
        parser.add_argument("numero_empleado")
        parser.add_argument("--csr", required=True)
        parser.add_argument("--salida", required=True, help="Archivo .cer (DER)")
        parser.add_argument("--dias", type=int, default=None)

    def handle(self, *args, **o):
        if settings.LLAVE["ENTORNO"] != "PRUEBAS" or not settings.LLAVE["HERRAMIENTAS_PRUEBA"]:
            raise CommandError("Solo en una PC de desarrollo (PRUEBAS y DJANGO_DEBUG=1): en el servidor se emite únicamente desde un expediente APROBADO")
        u = Usuario.objects.filter(username=o["numero_empleado"]).first()
        if u is None:
            raise CommandError("No existe ese usuario")
        try:
            cert = servicio.emitir(Path(o["csr"]).read_text(encoding="utf-8"), u, actor="sistema:laboratorio",
                                   dias=o["dias"])
        except ErrorPki as e:
            raise CommandError(e.mensaje) from e
        Path(o["salida"]).write_bytes(bytes(cert.der))
        self.stdout.write(self.style.SUCCESS(f"Emitido {cert.serie} → {o['salida']}"))
        self.stdout.write(f"  {cert.sujeto}")
