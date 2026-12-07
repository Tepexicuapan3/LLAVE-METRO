"""Exporta el certificado de la raíz (DER) para instalarlo en SIFE como raíz externa de confianza.

    python manage.py exportar_raiz --a D:\\secretos-dev\\raices\\llave-metro-raiz.cer

En SIFE (backend/.env): SIFE_RAICES_EXTERNAS=D:\\secretos-dev\\raices\\llave-metro-raiz.cer
"""

import hashlib
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from django.core.management.base import BaseCommand, CommandError

from apps.pki import servicio
from apps.pki.autoridad import ErrorPki


class Command(BaseCommand):
    help = "Exporta el certificado de la raíz en DER"

    def add_arguments(self, parser):
        parser.add_argument("--a", required=True, help="Archivo de salida (.cer)")

    def handle(self, *args, **o):
        try:
            der = servicio.ac().raiz.public_bytes(serialization.Encoding.DER)
        except ErrorPki as e:
            raise CommandError(e.mensaje) from e
        destino = Path(o["a"])
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(der)
        self.stdout.write(self.style.SUCCESS(f"Raíz exportada a {destino}"))
        # Para comprobar por otro canal que nadie cambió el archivo en el camino
        self.stdout.write(f"  SHA-256: {hashlib.sha256(der).hexdigest()}")
