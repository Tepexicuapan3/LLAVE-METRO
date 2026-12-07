"""Ceremonia de creación de la AC de laboratorio. Se corre UNA vez.

    python manage.py crear_ac

Crea raíz (RSA 4096), emisora (RSA 3072) y respondedor OCSP en LLAVE_AC_DATOS, fuera del repositorio. Pide la
contraseña de la RAÍZ en la terminal: guárdala aparte (sobre cerrado, gestor de secretos). El servidor no la conoce y
solo hace falta para renovar la CRL de la raíz. La URL pública (LLAVE_URL_PUBLICA) queda grabada en los certificados.
"""

import getpass

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.auditoria.servicio import registrar
from apps.pki import servicio
from apps.pki.autoridad import ARCHIVOS, ErrorPki, crear_ac


class Command(BaseCommand):
    help = "Crea la AC de laboratorio (raíz fuera de línea + emisora + OCSP)"

    def add_arguments(self, parser):
        parser.add_argument("--clave-raiz", help="Solo para scripts de PRUEBAS; sin ella se pide en la terminal")

    def handle(self, *args, **o):
        try:
            carpeta = servicio.carpeta()
        except ErrorPki as e:
            raise CommandError(e.mensaje) from e
        url = settings.LLAVE["URL_PUBLICA"]
        clave_raiz = o["clave_raiz"] or self._pedir()
        if len(clave_raiz) < 12:
            raise CommandError("La contraseña de la raíz debe tener al menos 12 caracteres")
        self.stdout.write(f"Creando la AC en {carpeta} con la URL {url} (queda grabada en los certificados)…")
        try:
            crear_ac(carpeta, url, settings.LLAVE["AC_CLAVE"], clave_raiz)
        except ErrorPki as e:
            raise CommandError(e.mensaje) from e
        servicio.reiniciar()
        raiz = servicio.ac().raiz
        registrar("ac.creada", actor="sistema:terminal", objeto_tipo="pki.ac", objeto_id="raiz",
                  datos={"url": url, "raiz_serie": format(raiz.serial_number, "x")})
        self.stdout.write(self.style.SUCCESS("AC creada."))
        self.stdout.write(f"  Raíz para SIFE:  python manage.py exportar_raiz --a <archivo>.cer")
        self.stdout.write(f"  Llave de la raíz: {carpeta / ARCHIVOS['raiz_llave']} (cifrada con la contraseña "
                          "que acabas de dar; respáldala junto con ella, fuera de este servidor)")

    def _pedir(self) -> str:
        c = getpass.getpass("Contraseña de la RAÍZ (mín. 12; distinta de LLAVE_AC_CLAVE): ")
        if c != getpass.getpass("Repítela: "):
            raise CommandError("Las contraseñas no coinciden")
        return c
