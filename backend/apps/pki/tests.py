import base64
import io
import shutil
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509 import ocsp
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.cuentas.models import Usuario
from apps.pki import servicio
from apps.pki.autoridad import ARCHIVOS, EKU_FIRMA_DOCUMENTOS, Autoridad, ErrorPki, crear_ac, renovar_crl_raiz
from apps.pki.models import Certificado

URL = "http://llave.prueba:8500"
CLAVE, CLAVE_RAIZ = "clave-servidor-de-prueba", "clave-raiz-de-prueba-larga"


def csr_de(llave, cn="ignorado por la AC") -> str:
    csr = (x509.CertificateSigningRequestBuilder()
           .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
           .sign(llave, hashes.SHA256()))
    return csr.public_bytes(serialization.Encoding.PEM).decode()


def rsa2048():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class ConAc(TestCase):
    """Una AC por clase (la raíz RSA 4096 tarda en generarse), en una carpeta temporal fuera del repo."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.carpeta = Path(tempfile.mkdtemp(prefix="llave-ac-"))
        crear_ac(cls.carpeta, URL, CLAVE, CLAVE_RAIZ)
        cls.ajustes = override_settings(LLAVE={**settings.LLAVE, "AC_DATOS": str(cls.carpeta), "AC_CLAVE": CLAVE,
                                               "URL_PUBLICA": URL})
        cls.ajustes.enable()
        servicio.reiniciar()

    @classmethod
    def tearDownClass(cls):
        cls.ajustes.disable()
        servicio.reiniciar()
        shutil.rmtree(cls.carpeta, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.titular = Usuario.objects.create_user(
            "10002", password="x", first_name="Rosa", apellido_paterno="Méndez", apellido_materno="Ortiz",
            curp="MEOR800101MDFNRS09", email="rosa@pruebas.local")

    def emitir(self, llave=None):
        return servicio.emitir(csr_de(llave or rsa2048()), self.titular)

    def pedir_ocsp(self, cert: x509.Certificate, emisor: x509.Certificate | None = None, metodo="post"):
        req = (ocsp.OCSPRequestBuilder().add_certificate(cert, emisor or servicio.ac().emisora.cert, hashes.SHA1())
               .build().public_bytes(serialization.Encoding.DER))
        if metodo == "post":
            r = self.client.post("/pki/ocsp", req, content_type="application/ocsp-request")
        else:
            r = self.client.get("/pki/ocsp/" + base64.b64encode(req).decode())
        self.assertEqual(r.status_code, 200)
        return ocsp.load_der_ocsp_response(r.content)


class JerarquiaTests(ConAc):
    def test_raiz_fuera_de_linea(self):
        ac = servicio.ac()
        self.assertFalse(hasattr(ac, "llave_raiz"))
        self.assertIsInstance(ac.raiz, x509.Certificate)  # solo el certificado, no la llave
        llave_raiz = (self.carpeta / ARCHIVOS["raiz_llave"]).read_bytes()
        with self.assertRaises(ValueError):  # la contraseña del servidor NO abre la raíz
            serialization.load_pem_private_key(llave_raiz, password=CLAVE.encode())
        serialization.load_pem_private_key(llave_raiz, password=CLAVE_RAIZ.encode())

    def test_cadena_y_extensiones_de_las_ac(self):
        ac = servicio.ac()
        ac.emisora.cert.verify_directly_issued_by(ac.raiz)
        ac.ocsp.cert.verify_directly_issued_by(ac.emisora.cert)
        self.assertEqual(ac.raiz.public_key().key_size, 4096)
        self.assertEqual(ac.emisora.cert.public_key().key_size, 3072)
        bc = ac.emisora.cert.extensions.get_extension_for_class(x509.BasicConstraints).value
        self.assertTrue(bc.ca)
        self.assertEqual(bc.path_length, 0)
        self.assertIn(ExtendedKeyUsageOID.OCSP_SIGNING,
                      ac.ocsp.cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value)

    def test_no_sobrescribe_una_ac(self):
        with self.assertRaises(ErrorPki) as e:
            crear_ac(self.carpeta, URL, CLAVE, CLAVE_RAIZ)
        self.assertEqual(e.exception.estado, 409)

    def test_contrasenas_distintas_obligatorias(self):
        with tempfile.TemporaryDirectory() as otra, self.assertRaises(ErrorPki):
            crear_ac(Path(otra), URL, "igual", "igual")

    def test_url_grabada_no_se_cambia(self):
        servicio.reiniciar()
        with override_settings(LLAVE={**settings.LLAVE, "URL_PUBLICA": "http://otra:9000"}):
            with self.assertRaises(ErrorPki) as e:
                servicio.ac()
            self.assertIn("grabada", e.exception.mensaje)
        servicio.reiniciar()

    def test_datos_dentro_del_repo_rechazados(self):
        with override_settings(LLAVE={**settings.LLAVE, "AC_DATOS": str(settings.BASE_DIR / "ac")}):
            with self.assertRaises(ErrorPki):
                servicio.carpeta()

    def test_clave_equivocada(self):
        with self.assertRaises(ErrorPki):
            Autoridad(self.carpeta, "otra-clave")

    def test_renovar_crl_raiz(self):
        antes = x509.load_der_x509_crl(servicio.ac().crl_raiz())
        vence = renovar_crl_raiz(self.carpeta, CLAVE_RAIZ)
        despues = x509.load_der_x509_crl(servicio.ac().crl_raiz())
        self.assertTrue(despues.is_signature_valid(servicio.ac().raiz.public_key()))
        self.assertGreaterEqual(despues.next_update_utc, antes.next_update_utc)
        self.assertEqual(vence, despues.next_update_utc)
        with self.assertRaises(ErrorPki):
            renovar_crl_raiz(self.carpeta, "no-es-la-clave")


class EmisionTests(ConAc):
    def test_perfil_del_certificado_del_titular(self):
        llave = rsa2048()
        registro = self.emitir(llave)
        cert = x509.load_der_x509_certificate(bytes(registro.der))
        ac = servicio.ac()
        cert.verify_directly_issued_by(ac.emisora.cert)
        # identidad: la pone LLAVE METRO, no la CSR
        s = cert.subject
        self.assertEqual(s.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value, "Rosa Méndez Ortiz")
        self.assertEqual(s.get_attributes_for_oid(NameOID.SERIAL_NUMBER)[0].value, "MEOR800101MDFNRS09")
        self.assertEqual(s.get_attributes_for_oid(NameOID.USER_ID)[0].value, "10002")
        self.assertNotIn("ignorado", s.rfc4514_string())
        # la llave es la de la CSR
        self.assertEqual(cert.public_key().public_numbers(), llave.public_key().public_numbers())
        # contrato con SIFE (C1 y C3)
        ku = cert.extensions.get_extension_for_class(x509.KeyUsage)
        self.assertTrue(ku.critical and ku.value.digital_signature and ku.value.content_commitment)
        aia = cert.extensions.get_extension_for_class(x509.AuthorityInformationAccess).value
        self.assertIn(f"{URL}/pki/ocsp", [d.access_location.value for d in aia])
        dp = cert.extensions.get_extension_for_class(x509.CRLDistributionPoints).value
        self.assertEqual(dp[0].full_name[0].value, f"{URL}/pki/crl/emisora.crl")
        eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        self.assertIn(EKU_FIRMA_DOCUMENTOS, eku)
        self.assertFalse(cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
        self.assertEqual((cert.not_valid_after_utc - cert.not_valid_before_utc).days, 730)
        # registro
        self.assertEqual(registro.serie, format(cert.serial_number, "x"))
        self.assertEqual(registro.estado, Certificado.Estado.VIGENTE)

    def test_acepta_ec_p256(self):
        self.emitir(ec.generate_private_key(ec.SECP256R1()))

    def test_rechaza_llaves_debiles_y_csr_falsas(self):
        debil = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        casos = {
            "rsa 1024": csr_de(debil),
            "curva": csr_de(ec.generate_private_key(ec.SECP256K1())),
            "basura": "-----BEGIN CERTIFICATE REQUEST-----\nAAAA\n-----END CERTIFICATE REQUEST-----\n",
        }
        for nombre, csr in casos.items():
            with self.subTest(nombre), self.assertRaises(ErrorPki):
                servicio.emitir(csr, self.titular)
        self.assertFalse(Certificado.objects.exists())

    def test_firma_de_csr_alterada(self):
        pem = csr_de(rsa2048())
        der = bytearray(x509.load_pem_x509_csr(pem.encode()).public_bytes(serialization.Encoding.DER))
        der[-5] ^= 0xFF  # se altera la firma
        alterada = "-----BEGIN CERTIFICATE REQUEST-----\n" + base64.encodebytes(bytes(der)).decode() + \
            "-----END CERTIFICATE REQUEST-----\n"
        with self.assertRaises(ErrorPki):
            servicio.emitir(alterada, self.titular)

    def test_una_llave_un_certificado(self):
        llave = rsa2048()
        self.emitir(llave)
        with self.assertRaises(ErrorPki) as e:
            self.emitir(llave)
        self.assertEqual(e.exception.estado, 409)

    def test_sin_curp_no_se_emite(self):
        self.titular.curp = None
        self.titular.save()
        with self.assertRaises(ErrorPki):
            self.emitir()


class RevocacionTests(ConAc):
    def test_ocsp_good_revoked_unknown(self):
        registro = self.emitir()
        cert = x509.load_der_x509_certificate(bytes(registro.der))
        r = self.pedir_ocsp(cert)
        self.assertEqual(r.response_status, ocsp.OCSPResponseStatus.SUCCESSFUL)
        self.assertEqual(r.certificate_status, ocsp.OCSPCertStatus.GOOD)
        # la respuesta la firma el respondedor delegado
        servicio.ac().ocsp.cert.public_key().verify(r.signature, r.tbs_response_bytes, padding.PKCS1v15(),
                                                    r.signature_hash_algorithm)

        servicio.revocar(registro, "perdida_medio", actor="usuario:90003")
        for metodo in ("post", "get"):
            r = self.pedir_ocsp(cert, metodo=metodo)
            self.assertEqual(r.certificate_status, ocsp.OCSPCertStatus.REVOKED)
            self.assertEqual(r.revocation_reason, x509.ReasonFlags.key_compromise)

        Certificado.objects.all().delete()
        self.assertEqual(self.pedir_ocsp(cert).certificate_status, ocsp.OCSPCertStatus.UNKNOWN)

    def test_ocsp_de_otro_emisor_y_peticion_mala(self):
        cert = x509.load_der_x509_certificate(bytes(self.emitir().der))
        r = self.pedir_ocsp(cert, emisor=servicio.ac().raiz)  # hash de emisor equivocado
        self.assertEqual(r.response_status, ocsp.OCSPResponseStatus.UNAUTHORIZED)
        r = self.client.post("/pki/ocsp", b"no es ocsp", content_type="application/ocsp-request")
        self.assertEqual(ocsp.load_der_ocsp_response(r.content).response_status,
                         ocsp.OCSPResponseStatus.MALFORMED_REQUEST)

    def test_crl_de_la_emisora(self):
        vigente, revocado = self.emitir(), self.emitir()
        servicio.revocar(revocado, "baja", actor="sistema")
        r = self.client.get("/pki/crl/emisora.crl")
        self.assertEqual(r["Content-Type"], "application/pkix-crl")
        crl = x509.load_der_x509_crl(r.content)
        self.assertTrue(crl.is_signature_valid(servicio.ac().emisora.cert.public_key()))
        self.assertIsNotNone(crl.get_revoked_certificate_by_serial_number(int(revocado.serie, 16)))
        self.assertIsNone(crl.get_revoked_certificate_by_serial_number(int(vigente.serie, 16)))

    def test_revocacion_definitiva_y_motivos(self):
        registro = self.emitir()
        with self.assertRaises(ErrorPki):
            servicio.revocar(registro, "porque si", actor="sistema")
        servicio.revocar(registro, "robo", actor="sistema")
        with self.assertRaises(ErrorPki) as e:
            servicio.revocar(registro, "robo", actor="sistema")
        self.assertEqual(e.exception.estado, 409)


class PublicacionTests(ConAc):
    def test_certificados_de_la_ac_sin_sesion(self):
        r = self.client.get("/pki/raiz.cer")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pkix-cert")
        self.assertEqual(x509.load_der_x509_certificate(r.content), servicio.ac().raiz)
        r = self.client.get("/pki/emisora.pem")
        self.assertEqual(x509.load_pem_x509_certificate(r.content), servicio.ac().emisora.cert)
        self.assertEqual(self.client.get("/pki/crl/raiz.crl").status_code, 200)
        self.assertEqual(self.client.get("/pki/raiz.key").status_code, 404)  # nada más que lo público

    def test_comandos(self):
        salida = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "raiz.cer"
            call_command("exportar_raiz", "--a", str(destino), stdout=salida)
            self.assertEqual(x509.load_der_x509_certificate(destino.read_bytes()), servicio.ac().raiz)
            csr = Path(tmp) / "p.csr"
            csr.write_text(csr_de(rsa2048()), encoding="utf-8")
            call_command("emitir_laboratorio", "10002", "--csr", str(csr), "--salida", str(Path(tmp) / "p.cer"),
                         stdout=salida)
        serie = Certificado.objects.get().serie
        call_command("revocar_certificado", serie, "--motivo", "compromiso_llave", stdout=salida)
        self.assertEqual(Certificado.objects.get().estado, Certificado.Estado.REVOCADO)


class SinAcTests(TestCase):
    def test_sin_ac_responde_503(self):
        with tempfile.TemporaryDirectory() as vacia, override_settings(
                LLAVE={**settings.LLAVE, "AC_DATOS": vacia}):
            servicio.reiniciar()
            r = self.client.get("/pki/raiz.cer")
            self.assertEqual(r.status_code, 503)
            self.assertIn("crear_ac", r.json()["detail"])
        servicio.reiniciar()
