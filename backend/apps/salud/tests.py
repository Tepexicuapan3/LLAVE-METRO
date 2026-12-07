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


class UsuarioTests(TestCase):
    def test_id_es_uuid(self):
        u = get_user_model().objects.create_user("titular1", password="Contrasena-de-prueba-1")
        self.assertIsInstance(u.pk, uuid.UUID)
