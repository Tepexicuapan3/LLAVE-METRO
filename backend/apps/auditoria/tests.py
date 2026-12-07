from django.contrib.auth.models import Group
from django.test import Client, TestCase

from apps.auditoria.models import Registro
from apps.auditoria.servicio import registrar
from apps.cuentas.models import Usuario
from apps.cuentas.roles import ADMIN, AUDITOR, TITULAR


def personal(numero, *roles) -> Client:
    u = Usuario.objects.create_user(numero, password="x")
    u.groups.set(Group.objects.filter(name__in=roles))
    c = Client()
    c.force_login(u)
    s = c.session
    s["mfa"] = True
    s.save()
    return c


class BitacoraTests(TestCase):
    def setUp(self):
        registrar("usuario.registro", actor="usuario:10002", objeto_tipo="cuentas.usuario", objeto_id="a")
        registrar("certificado.emitido", actor="usuario:10002", objeto_tipo="pki.certificado", objeto_id="b")
        registrar("certificado.revocado", actor="usuario:90003", objeto_tipo="pki.certificado", objeto_id="b")

    def test_solo_el_auditor(self):
        self.assertEqual(personal("90001", ADMIN).get("/api/auditoria/registros/").status_code, 403)
        self.assertEqual(personal("10002", TITULAR).get("/api/auditoria/registros/").status_code, 403)
        self.assertEqual(Client().get("/api/auditoria/registros/").status_code, 403)
        self.assertEqual(personal("90005", AUDITOR).get("/api/auditoria/registros/").status_code, 200)

    def test_filtros_y_orden(self):
        c = personal("90005", AUDITOR)
        r = c.get("/api/auditoria/registros/?accion=certificado.").json()
        self.assertEqual([x["accion"] for x in r["results"]], ["certificado.revocado", "certificado.emitido"])
        r = c.get("/api/auditoria/registros/?actor=90003").json()
        self.assertEqual(r["count"], 1)
        self.assertEqual(c.get("/api/auditoria/registros/?desde=ayer").status_code, 400)

    def test_verificar_detecta_alteracion(self):
        c = personal("90005", AUDITOR)
        self.assertTrue(c.get("/api/auditoria/verificar/").json()["ok"])
        Registro.objects.filter(accion="certificado.emitido").update(actor="usuario:otro")
        r = c.get("/api/auditoria/verificar/").json()
        self.assertFalse(r["ok"])
        self.assertIn("alterado", r["motivo"])

    def test_no_se_modifica_por_la_api(self):
        c = personal("90005", AUDITOR)
        self.assertEqual(c.post("/api/auditoria/registros/", {}).status_code, 405)


class AvisoTests(TestCase):
    def test_aviso_publico_y_marcado_como_borrador(self):
        r = Client().get("/api/cuentas/aviso/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("BORRADOR", r.json()["texto"])
        self.assertTrue(r.json()["version"])
