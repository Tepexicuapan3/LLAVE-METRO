"""Emisión de punta a punta con una llave y una CSR generadas por el NAVEGADOR (frontend/src/lib/llave.ts).

El vector de abajo lo produjo `LLAVE_VECTOR=<carpeta> pnpm test` en el portal. Si alguien cambia el formato del .key,
estas pruebas fallan. Contraseña de la llave de prueba: Llave-de-prueba-2026.
"""

import base64

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import Client, TestCase

from apps.cuentas.models import Usuario
from apps.cuentas.roles import APROBADOR, TITULAR, VERIFICADOR
from apps.expedientes import servicio
from apps.expedientes.models import Estado
from apps.pki.models import Certificado
from apps.pki.tests import ConAc

CONTRASENA = "Tramite-Seguro-2026"
CONTRASENA_LLAVE = b"Llave-de-prueba-2026"
VALIDACION = {"identificacion": "INE", "vigente": True, "coincide_foto": True, "coincide_datos": True}

# Generado por el navegador (WebCrypto + @peculiar/x509). No es secreto: es una llave de prueba.
LLAVE_B64 = (
    "MIIFNjBgBgkqhkiG9w0BBQ0wUzAyBgkqhkiG9w0BBQwwJQQQzj1TdclIncnSJOk/6HBR5wIDCSfAMAwGCCqGSIb3DQIJBQAwHQYJ"
    "YIZIAWUDBAEqBBA5pOHb80oqs+c+vyPz+FwaBIIE0AAS+rQKmjqpwcknnuI4L48oIYdXMvGpz5IKT0TFlHRvGaWe0oAeH7JhxOjZ"
    "F+N2lzXbXLX1M0+mqt5jFfKg3TGnBGREEPVthTASlImu1oVzDYptP/Kr+qQweRf1rUrMwhqmBts9n/SwPIJPWsa2u5gCIkS8NOwf"
    "OGr0wEUGP1eAOI9YRd4VJfQYhXD7FRUOClzja84XAf0q3QPsmTkz9n+Z5DlsGY1cIwm3NHwDGSCO/Zpgr/+TPdQntjuYzcQ3/jjn"
    "lMVZ6li3SnAvB+mP50ncLeNICdeGyJj0W3aois/2R5w2tgqxYaLG0zJ0ZU1vINhXZcSdb4mWy8eIQ40K58D/VsUJhqXMmvS9MGC1"
    "EvWnlSA5krejnZA7xs+ulCP90SicLa1mEch04x1wI6FHLVkLKTJSfi9WEoBLUOei04lUAQw/EwqLYSTZDj8lVBfVrtjfnZOdmKNE"
    "7JYW+5owKCMMxcLJUsHOFpty6KILfq3X/IL4JQm5YIVpVgQjPeV9AYq+8lZnLdTuURWeZ8VAz4mrcFdDlyj7te0bXZbdrxLA32LU"
    "mtwQk0ZLQqUCPqIpJB3quSL3uTyIm6WPb+shkLBMdvxjctqxjPeQil2TuTAXpL7sd0ZpW1dFRFYbT7sNzZIcOhQgIPQ/z/LluFT6"
    "PyL31ngYClDBDd4iHAxaaDGBMWW931cVsizdTEhCyfOzQjZEMuK2YC5zb/GLg3ks+k1t+lB2A7Qy0fUHgR7DYy4lsFj5L9kj49I8"
    "JqFAV466x3LCjpJVTa4hn4fbHFiaXj+qrEcKwo7qqDOvDcU32AqI1qz1PeCCkldOhJDAgFDp3nMAE0ENv1to2FZFK5LvD6zBMTPb"
    "PoVHVd6Ur0vfQ5wKdn6YE3fYFH4+mubB9u6r/HFNmlTfoLNHRiGFhA8hgpLfbUNE7h9IjXNSWJxCOrcER90XAFio98xpzRFTunJc"
    "9R/Ye7d6+0/vkXR6ERwV7DVaDOqgqS0nr2m83av3TNvmWywVYDAoUaflknlP3l2o0w+hboCLHV3LThWoe8g7S2BE1dSskgSS9I27"
    "e1s14bt77oSYPxw4ZudwCQydXnxcr9XCsNCUvBN82Ekyucp8VsiX3Anj58KbLk54Fj1YzM7v146Ny5KnhBlXiFD/ptABlv9z5zI7"
    "nrwnkVgwvnUFYlJpIM6o15A+HGWVaiHZII6xA9Oc5EoZhSvxs8IVCjhbpo99iowiXjUfPKpHUKg0DIcW+JEmXHfAtFSq6OH8+UYH"
    "2CQs1+m+yE/mx3BtnjOKlvpvwjYUNovZTYPWUgUC/Svc45EW8oIYmLunwevD83oUeFgTLSrwJLkbRRtyLDGq6Tr0MruJTTb1fEr1"
    "cId0hxEFLT1q3XkMypj0+0SvmzpE6CFJv6LFSUVFZzFL8bjjbiNdvpy4ZjlwgXPrxcG7C1COSq+j0HmkQHN7/wLegmEQx+Sgn9KN"
    "tajHdYIsdecYgedhgpB+G3JOqaoYne2yTVmezagfe7DEL64B33Yv94lahFYV6PIptKdQzZ4MVBvxtpPkRKLMNARfkiOK5HtQ4rUj"
    "x2PLBRS3r7IYsNwJKK/dEQ/9Bgwe9iUHXdtR6aSUucwNae6ix5sxufznC876aNMYSmYf7Hmw59O4hHIhnS5y"
)
CSR_PEM = """-----BEGIN CERTIFICATE REQUEST-----
MIICVTCCAT0CAQAwEDEOMAwGA1UEAxMFMTAwMDIwggEiMA0GCSqGSIb3DQEBAQUA
A4IBDwAwggEKAoIBAQCN3Id9xwZqS+XzqKawHDy0ETqmAN/vKL54C9kbRf4NxDLP
BkAk0s/u4McQ5nxhLLcIH0VIl5omibHf5RRHgb/YSQlfYMdjsWEtTW+uN4e/Pezh
JTx0BkSigMedv+Z2iSt1IJ4ISKwGUwDLOTsb9fa6av2XKsKWaW672EPY3h4Bl/ux
O9IMQaJ6JucZpi/IDzFu3EYQ7M+aCfcpn/3uBSxmVgVW+z3QO8V6Q6/9qXXJ2xHi
Vu+oePG3U2tCBcr80e2W2VWdBKvTHplK7MMaYEWlINqNgfFGq9OGAZ7dqs6P0ZQ9
tSGkBMIhPHT+vKn1vfJQZhZCrKjOPCRTkKskWSXfAgMBAAGgADANBgkqhkiG9w0B
AQsFAAOCAQEAV0MxE5KYdnmrmWW32rUADPLT8a3yL8YY12CnCI4vdS6XzzNNCeMh
v5ODOKzUcu//+OcNsrFsXebKVFAdTtktjj59DjBDNX4r7YefQ1QwsFXhI0mWWnLp
YqzbBgXm4I5nTEruLopPF8FmO0eYTtxt6kFqgufw6L3n/kEiF+venTbz47n0dJUN
SzWAAo3avt4D9M7F5SA3PlFHz3LL+eDosCzuiISFTX9DAl1AEIwzSFhB7WWNuGZd
YpjxzHDBra2YkYBziFh1vzDzfqKmfsjkAscj/hOuRYcNGHqzXYNAH8v/FRowsTe/
vgUmva5N8BvQN7p6SNC9FusopM37IGRg9Q==
-----END CERTIFICATE REQUEST-----"""


class LlaveDelNavegadorTests(TestCase):
    """El formato que produce frontend/src/lib/llave.ts lo abre `cryptography` (y por lo tanto OpenSSL y SIFE)."""

    def test_vector_abre_con_su_contrasena_y_hace_pareja(self):
        llave = serialization.load_der_private_key(base64.b64decode("".join(LLAVE_B64)), password=CONTRASENA_LLAVE)
        self.assertEqual(llave.key_size, 2048)
        csr = x509.load_pem_x509_csr(CSR_PEM.encode())
        self.assertTrue(csr.is_signature_valid)
        self.assertEqual(csr.public_key().public_numbers(), llave.public_key().public_numbers())
        with self.assertRaises(ValueError):
            serialization.load_der_private_key(base64.b64decode("".join(LLAVE_B64)), password=b"otra")


class EmisionDesdeExpedienteTests(ConAc):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.verificador = Usuario.objects.create_user("90002", password="x")
        self.verificador.groups.set(Group.objects.filter(name=VERIFICADOR))
        self.aprobador = Usuario.objects.create_user("90003", password="x")
        self.aprobador.groups.set(Group.objects.filter(name=APROBADOR))
        self.titular.set_password(CONTRASENA)
        self.titular.save()
        self.titular.groups.set(Group.objects.filter(name=TITULAR))
        self.exp = servicio.abrir(self.titular)
        self.client.post("/api/cuentas/login/", {"numero_empleado": "10002", "contrasena": CONTRASENA},
                         content_type="application/json")

    def aprobar(self):
        self.exp = servicio.transicionar(self.exp, "enviar", self.titular)
        self.exp = servicio.transicionar(self.exp, "validar_identidad", self.verificador, datos=VALIDACION)
        self.exp = servicio.transicionar(self.exp, "aprobar", self.aprobador)

    def solicitar(self, csr=CSR_PEM, contrasena=CONTRASENA):
        return self.client.post("/api/expedientes/mio/certificado/", {"csr": csr, "contrasena": contrasena},
                                content_type="application/json")

    def test_emision_con_la_csr_del_navegador(self):
        self.aprobar()
        r = self.solicitar()
        self.assertEqual(r.status_code, 201, r.content)
        self.exp.refresh_from_db()
        self.assertEqual(self.exp.estado, Estado.CERTIFICADO_EMITIDO)
        cert = Certificado.objects.get()
        self.assertEqual(cert.expediente, self.exp)
        self.assertEqual(self.exp.eventos.get(accion="emitir").datos["serie"], cert.serie)
        # el .cer descargado lleva la llave pública de la .key del navegador
        descarga = self.client.get(f"/api/certificados/{cert.id}/descargar/")
        self.assertEqual(descarga["Content-Disposition"], 'attachment; filename="10002.cer"')
        llave = serialization.load_der_private_key(base64.b64decode("".join(LLAVE_B64)), password=CONTRASENA_LLAVE)
        emitido = x509.load_der_x509_certificate(descarga.content)
        self.assertEqual(emitido.public_key().public_numbers(), llave.public_key().public_numbers())
        self.assertEqual(self.client.get("/api/certificados/mios/").json()[0]["serie"], cert.serie)

    def test_contrasena_de_la_cuenta_equivocada_cuenta_para_el_bloqueo(self):
        self.aprobar()
        r = self.solicitar(contrasena="no-es-la-mia")
        self.assertEqual(r.status_code, 401)
        self.titular.refresh_from_db()
        # si el fallo se registrara dentro de la transacción de emisión, el rollback lo borraría
        self.assertEqual(self.titular.intentos_fallidos, 1)
        self.assertFalse(Certificado.objects.exists())

    def test_sin_aprobar_no_hay_certificado(self):
        r = self.solicitar()
        self.assertEqual(r.status_code, 409)
        self.assertFalse(Certificado.objects.exists())

    def test_misma_llave_no_se_reusa(self):
        self.aprobar()
        self.assertEqual(self.solicitar().status_code, 201)
        servicio.transicionar(self.exp, "revocar", self.aprobador, motivo="Perdió la memoria USB con su llave",
                              datos={"motivo_revocacion": "perdida_medio"})
        self.assertEqual(Certificado.objects.get().estado, Certificado.Estado.REVOCADO)  # también en la AC
        nuevo = servicio.abrir(self.titular)
        for accion, actor, datos in (("enviar", self.titular, None), ("validar_identidad", self.verificador,
                                     VALIDACION), ("aprobar", self.aprobador, None)):
            nuevo = servicio.transicionar(nuevo, accion, actor, datos=datos)
        r = self.solicitar()
        self.assertEqual(r.status_code, 409)
        self.assertIn("llave nueva", r.json()["detail"])

    def test_otro_usuario_no_descarga(self):
        self.aprobar()
        cert_id = self.solicitar().json()["id"]
        otro = Client()
        Usuario.objects.create_user("10009", password=CONTRASENA).groups.set(Group.objects.filter(name=TITULAR))
        otro.post("/api/cuentas/login/", {"numero_empleado": "10009", "contrasena": CONTRASENA},
                  content_type="application/json")
        self.assertEqual(otro.get(f"/api/certificados/{cert_id}/descargar/").status_code, 404)
