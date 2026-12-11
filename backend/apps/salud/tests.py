import uuid
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase


class SaludTests(TestCase):
    def test_responde_sin_sesion(self):
        r = self.client.get("/api/salud/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["estado"], "ok")
        self.assertEqual(r.json()["base"], "ok")
        self.assertEqual(r.json()["entorno"], "PRUEBAS")

    def test_base_caida_da_503_sin_detalles(self):
        with mock.patch("apps.salud.views.connection.cursor", side_effect=RuntimeError("clave=secreta")):
            r = self.client.get("/api/salud/")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["base"], "error")
        self.assertNotIn("secreta", r.content.decode())

    def test_api_cerrada_por_defecto(self):
        r = self.client.get("/api/esquema/")
        self.assertEqual(r.status_code, 403)


class RepositorioTests(TestCase):
    def test_gitignore_no_oculta_codigo(self):
        """Un patrón de carpeta sin anclar en .gitignore escondió una app entera (backend/apps/expedientes)."""
        import shutil
        import subprocess
        from pathlib import Path

        from django.conf import settings

        repo = settings.BASE_DIR.parent
        if not shutil.which("git") or not (repo / ".git").exists():
            self.skipTest("Sin git o fuera del repositorio")
        codigo = [str(p.relative_to(repo)) for carpeta in ("backend", "frontend/src")
                  for p in (repo / carpeta).rglob("*")
                  if p.suffix in {".py", ".ts", ".tsx"}
                  and not {"node_modules", "__pycache__", "venv", ".venv"} & set(p.parts)]
        r = subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(codigo), capture_output=True,
                           text=True, cwd=repo)
        ignorados = [linea for linea in r.stdout.splitlines() if linea.strip()]
        self.assertEqual(ignorados, [], f".gitignore oculta código: {ignorados}")


class UsuarioTests(TestCase):
    def test_id_es_uuid(self):
        u = get_user_model().objects.create_user("titular1", password="Contrasena-de-prueba-1")
        self.assertIsInstance(u.pk, uuid.UUID)
