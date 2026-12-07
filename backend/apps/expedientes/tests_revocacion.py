"""Fase 8: revocar (titular y aprobador) y renovar con la llave vigente."""

import base64
import time
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509 import ocsp
from cryptography.x509.oid import NameOID
from django.conf import settings
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import Client, override_settings

from apps.cuentas.models import Usuario
from apps.cuentas.roles import APROBADOR, TITULAR, VERIFICADOR
from apps.expedientes import servicio
from apps.expedientes.models import Estado, Expediente
from apps.pki.models import Certificado
from apps.pki.tests import ConAc

CONTRASENA = "Tramite-Seguro-2026"
VALIDACION = {"identificacion": "INE", "vigente": True, "coincide_foto": True, "coincide_datos": True}


def llave_rsa():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def csr_de(llave) -> str:
    return (x509.CertificateSigningRequestBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "x")]))
            .sign(llave, hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode())


def renovacion_abierta(dias=1000):
    return override_settings(LLAVE={**settings.LLAVE, "RENOVACION_DIAS": dias})


class Base(ConAc):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.titular.set_password(CONTRASENA)
        self.titular.save()
        self.titular.groups.set(Group.objects.filter(name=TITULAR))
        self.verificador = Usuario.objects.create_user("90002", password="x")
        self.verificador.groups.set(Group.objects.filter(name=VERIFICADOR))
        self.aprobador = Usuario.objects.create_user("90003", password="x")
        self.aprobador.groups.set(Group.objects.filter(name=APROBADOR))
        # titular con certificado emitido por el flujo normal, y su llave privada
        self.llave = llave_rsa()
        exp = servicio.abrir(self.titular)
        exp = servicio.transicionar(exp, "enviar", self.titular)
        exp = servicio.transicionar(exp, "validar_identidad", self.verificador, datos=VALIDACION)
        servicio.transicionar(exp, "aprobar", self.aprobador)
        self.cert = servicio.solicitar_certificado(self.titular, csr_de(self.llave), CONTRASENA)
        self.exp = Expediente.objects.get(pk=exp.pk)
        self.cliente = Client()
        self.cliente.post("/api/cuentas/login/", {"numero_empleado": "10002", "contrasena": CONTRASENA},
                          content_type="application/json")

    def personal(self, u) -> Client:
        c = Client()
        c.force_login(u)
        s = c.session
        s["mfa"] = True  # como si hubiera pasado por su TOTP
        s.save()
        return c

    def estado_ocsp(self, cert: Certificado):
        return self.pedir_ocsp(x509.load_der_x509_certificate(bytes(cert.der))).certificate_status


class RevocacionTests(Base):
    def test_el_aprobador_revoca_y_la_ac_lo_reporta(self):
        """Regresión: antes solo cambiaba el expediente y el OCSP seguía diciendo GOOD."""
        c = self.personal(self.aprobador)
        url = f"/api/expedientes/{self.exp.id}/transicion/"
        r = c.post(url, {"accion": "revocar", "motivo": "Baja del empleado en recursos humanos"},
                   content_type="application/json")
        self.assertEqual(r.status_code, 400)  # sin motivo_revocacion
        r = c.post(url, {"accion": "revocar", "motivo": "Baja del empleado en recursos humanos",
                         "datos": {"motivo_revocacion": "baja"}}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.cert.refresh_from_db()
        self.assertEqual(self.cert.estado, Certificado.Estado.REVOCADO)
        self.assertEqual(self.cert.motivo_revocacion, "baja")
        self.assertEqual(self.estado_ocsp(self.cert), ocsp.OCSPCertStatus.REVOKED)

    def test_el_titular_revoca_el_suyo(self):
        url = f"/api/certificados/{self.cert.id}/revocar/"
        r = self.cliente.post(url, {"motivo_revocacion": "perdida_medio", "contrasena": "no-es"},
                              content_type="application/json")
        self.assertEqual(r.status_code, 401)
        self.titular.refresh_from_db()
        self.assertEqual(self.titular.intentos_fallidos, 1)  # el fallo NO se pierde en un rollback
        r = self.cliente.post(url, {"motivo_revocacion": "baja", "contrasena": CONTRASENA},
                              content_type="application/json")
        self.assertEqual(r.status_code, 400)  # "baja" es del aprobador, no del titular
        r = self.cliente.post(url, {"motivo_revocacion": "perdida_medio", "contrasena": CONTRASENA},
                              content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["estado"], "REVOCADO")
        self.exp.refresh_from_db()
        self.assertEqual(self.exp.estado, Estado.CERTIFICADO_REVOCADO)
        self.assertIn("memoria USB", self.exp.motivo)
        self.assertEqual(self.estado_ocsp(self.cert), ocsp.OCSPCertStatus.REVOKED)
        # puede tramitar uno nuevo
        self.assertEqual(self.cliente.post("/api/expedientes/mio/").status_code, 201)

    def test_nadie_revoca_el_certificado_de_otro(self):
        otro = Usuario.objects.create_user("10009", password=CONTRASENA)
        c = Client()
        c.post("/api/cuentas/login/", {"numero_empleado": "10009", "contrasena": CONTRASENA},
               content_type="application/json")
        r = c.post(f"/api/certificados/{self.cert.id}/revocar/",
                   {"motivo_revocacion": "perdida_medio", "contrasena": CONTRASENA}, content_type="application/json")
        self.assertEqual(r.status_code, 404)
        self.assertTrue(otro.pk)
        self.cert.refresh_from_db()
        self.assertEqual(self.cert.estado, Certificado.Estado.VIGENTE)


class RenovacionTests(Base):
    def firmar_reto(self, llave, reto_b64: str) -> str:
        datos = servicio.ETIQUETA_RETO + base64.b64decode(reto_b64)
        return base64.b64encode(llave.sign(datos, padding.PKCS1v15(), hashes.SHA256())).decode()

    def renovar(self, llave_actual, llave_nueva):
        reto = self.cliente.post("/api/certificados/renovacion/reto/").json()["reto"]
        return self.cliente.post("/api/certificados/renovacion/",
                                 {"firma_reto": self.firmar_reto(llave_actual, reto), "csr": csr_de(llave_nueva)},
                                 content_type="application/json")

    def test_fuera_de_los_ultimos_dias_no_se_renueva(self):
        with renovacion_abierta(dias=30):  # recién emitido: le quedan ~730 días
            r = self.cliente.post("/api/certificados/renovacion/reto/")
        self.assertEqual(r.status_code, 409)

    def test_renovar_con_la_llave_vigente(self):
        nueva = llave_rsa()
        with renovacion_abierta():
            r = self.renovar(self.llave, nueva)
        self.assertEqual(r.status_code, 201, r.content)
        self.cert.refresh_from_db()
        self.assertEqual(self.cert.estado, Certificado.Estado.REVOCADO)
        self.assertEqual(self.cert.motivo_revocacion, "reemplazado")
        nuevo = Certificado.objects.get(serie=r.json()["serie"])
        self.assertEqual(nuevo.estado, Certificado.Estado.VIGENTE)
        emitido = x509.load_der_x509_certificate(bytes(nuevo.der))
        self.assertEqual(emitido.public_key().public_numbers(), nueva.public_key().public_numbers())
        self.exp.refresh_from_db()
        self.assertEqual(self.exp.estado, Estado.CERTIFICADO_REVOCADO)
        self.assertEqual(nuevo.expediente.estado, Estado.CERTIFICADO_EMITIDO)
        self.assertEqual(nuevo.expediente.eventos.get(accion="renovar").datos["renueva"], self.cert.serie)
        self.assertEqual(self.estado_ocsp(self.cert), ocsp.OCSPCertStatus.REVOKED)
        self.assertEqual(self.estado_ocsp(nuevo), ocsp.OCSPCertStatus.GOOD)

    def test_firma_con_otra_llave_no_renueva_y_el_reto_no_se_reusa(self):
        with renovacion_abierta():
            reto = self.cliente.post("/api/certificados/renovacion/reto/").json()["reto"]
            cuerpo = {"firma_reto": self.firmar_reto(llave_rsa(), reto), "csr": csr_de(llave_rsa())}
            r = self.cliente.post("/api/certificados/renovacion/", cuerpo, content_type="application/json")
            self.assertEqual(r.status_code, 403)
            cuerpo["firma_reto"] = self.firmar_reto(self.llave, reto)  # ahora bien firmado, pero el reto ya se usó
            r = self.cliente.post("/api/certificados/renovacion/", cuerpo, content_type="application/json")
            self.assertEqual(r.status_code, 400)
        self.cert.refresh_from_db()
        self.assertEqual(self.cert.estado, Certificado.Estado.VIGENTE)

    def test_si_falla_la_emision_el_anterior_sigue_vigente(self):
        """Todo o nada: con la MISMA llave la AC no emite, y la revocación del anterior se deshace."""
        with renovacion_abierta():
            r = self.renovar(self.llave, self.llave)
        self.assertEqual(r.status_code, 409)
        self.assertIn("llave nueva", r.json()["detail"])
        self.cert.refresh_from_db()
        self.assertEqual(self.cert.estado, Certificado.Estado.VIGENTE)
        self.exp.refresh_from_db()
        self.assertEqual(self.exp.estado, Estado.CERTIFICADO_EMITIDO)
        self.assertEqual(Certificado.objects.count(), 1)
        self.assertEqual(self.estado_ocsp(self.cert), ocsp.OCSPCertStatus.GOOD)

    def test_reto_vencido(self):
        with renovacion_abierta():
            reto = self.cliente.post("/api/certificados/renovacion/reto/").json()["reto"]
            despues = time.time() + servicio.VIDA_RETO + 1
            with mock.patch("time.time", return_value=despues):
                r = self.cliente.post("/api/certificados/renovacion/", {
                    "firma_reto": self.firmar_reto(self.llave, reto), "csr": csr_de(llave_rsa())},
                    content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("venció", r.json()["detail"])
