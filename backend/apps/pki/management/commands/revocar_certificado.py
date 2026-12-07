"""Revoca un certificado desde la terminal (la pantalla llega en la fase 8). Es definitivo.

    python manage.py revocar_certificado <serie> --motivo compromiso_llave
"""

from django.core.management.base import BaseCommand, CommandError

from apps.pki import servicio
from apps.pki.autoridad import MOTIVOS, ErrorPki
from apps.pki.models import Certificado


class Command(BaseCommand):
    help = "Revoca un certificado (definitivo)"

    def add_arguments(self, parser):
        parser.add_argument("serie")
        parser.add_argument("--motivo", required=True, choices=sorted(MOTIVOS))

    def handle(self, *args, **o):
        cert = Certificado.objects.filter(serie=o["serie"].lower()).first()
        if cert is None:
            raise CommandError("No existe un certificado con esa serie")
        try:
            servicio.revocar(cert, o["motivo"], actor="sistema:terminal")
        except ErrorPki as e:
            raise CommandError(e.mensaje) from e
        self.stdout.write(self.style.SUCCESS(f"Revocado {cert.serie} ({o['motivo']}). OCSP y CRL ya lo reportan."))
