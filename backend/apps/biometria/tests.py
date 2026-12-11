"""Emisión PRESENCIAL con biometría (docs/PLAN-EMISION-BIOMETRICA.md, fase 1.4)."""

import base64
from datetime import timedelta

from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from django.conf import settings
from django.contrib.auth.models import Group
from django.db import connection
from django.test import Client, override_settings
from django.utils import timezone

from apps.cuentas.models import Usuario
from apps.cuentas.permisos import SESION_MFA
from apps.cuentas.roles import APROBADOR, OFICIAL_EMISION, TITULAR, VERIFICADOR
from apps.expedientes import servicio
from apps.expedientes.models import Estado
from apps.expedientes.servicio import ErrorExpediente
from apps.expedientes.tests_emision import CONTRASENA_LLAVE, CSR_PEM, LLAVE_B64
from apps.pki.models import Certificado
from apps.pki.tests import ConAc

from .models import Comprobacion, Enrolamiento
from .views import EmisionSerializer

CONTRASENA = "Tramite-Seguro-2026"
HUELLA = {"tipo": "simulada", "token": "10002"}  # el "dedo" del titular
AJENA = {"tipo": "simulada", "token": "99999"}
VALIDACION = {"identificacion": "INE", "vigente": True, "coincide_foto": True, "coincide_datos": True,
              "ultimos_digitos": "4821", "vigencia": timezone.now().year + 3}


def personal(numero, rol):
    u = Usuario.objects.create_user(numero, password=CONTRASENA)
    u.groups.set(Group.objects.filter(name=rol))
    return u


def entrar(u) -> Client:
    c = Client()
    c.force_login(u)
    sesion = c.session
    sesion[SESION_MFA] = True
    sesion.save()
    return c


class EmisionPresencialTests(ConAc):
    def setUp(self):
        super().setUp()
        ajustes = override_settings(LLAVE={**settings.LLAVE, "EMISION_PRESENCIAL": True,
                                           "BIOMETRIA_DRIVER": "simulado",
                                           "LLAVES_CIFRADO": [Fernet.generate_key().decode()]})
        ajustes.enable()
        self.addCleanup(ajustes.disable)
        self.titular.set_password(CONTRASENA)
        self.titular.save()
        self.titular.groups.set(Group.objects.filter(name=TITULAR))
        self.verificador = personal("90002", VERIFICADOR)
        self.aprobador = personal("90003", APROBADOR)
        self.oficial = personal("90004", OFICIAL_EMISION)
        self.exp = servicio.abrir(self.titular)
        self.exp = servicio.transicionar(self.exp, "enviar", self.titular)
        self.v, self.o = entrar(self.verificador), entrar(self.oficial)
        self.t = Client()
        self.t.force_login(self.titular)
        self.assertEqual(self.t.post("/api/expedientes/mio/consentimiento-biometrico/", {"acepto": True},
                                     content_type="application/json").status_code, 200)

    # ------------------------------------------------------------------------------------------ ayudas

    def enrolar(self, cliente=None, muestra=HUELLA, modalidad="FINGERPRINT", posicion="INDICE_DERECHO"):
        return (cliente or self.v).post(f"/api/expedientes/{self.exp.id}/biometria/",
                                        {"modalidad": modalidad, "posicion": posicion, "muestra": muestra},
                                        content_type="application/json")

    def aprobar(self):
        self.assertEqual(self.enrolar().status_code, 201)
        self.exp = servicio.transicionar(self.exp, "validar_identidad", self.verificador, datos=VALIDACION)
        self.exp = servicio.transicionar(self.exp, "aprobar", self.aprobador)

    def comparar(self, muestra=HUELLA, cliente=None, modalidad="FINGERPRINT", posicion="INDICE_DERECHO"):
        return (cliente or self.o).post(f"/api/ventanilla/{self.exp.id}/comparar/",
                                        {"modalidad": modalidad, "posicion": posicion, "muestra": muestra},
                                        content_type="application/json")

    def emitir(self, comprobacion, cliente=None):
        return (cliente or self.o).post(f"/api/ventanilla/{self.exp.id}/certificado/",
                                        {"csr": CSR_PEM, "comprobacion": str(comprobacion)},
                                        content_type="application/json")

    # ------------------------------------------------------------------------------------------ enrolar

    def test_plantilla_cifrada_en_la_base_y_nunca_en_la_api(self):
        r = self.enrolar()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotIn("plantilla", r.json()["enrolados"][0])
        with connection.cursor() as cur:
            cur.execute("SELECT plantilla FROM biometria_enrolamiento")
            (crudo,) = cur.fetchone()
        self.assertTrue(crudo.startswith("cifrado:"))
        self.assertNotIn("10002", crudo)

    def test_solo_el_verificador_enrola_y_solo_en_revision(self):
        self.assertEqual(self.enrolar(cliente=self.o).status_code, 403)
        self.titular.groups.add(Group.objects.get(name=VERIFICADOR))
        self.assertEqual(self.enrolar(cliente=entrar(self.titular)).status_code, 403)  # su propia biometría
        self.assertEqual(self.enrolar().status_code, 201)
        self.aprobar_sin_enrolar()
        self.assertEqual(self.enrolar().status_code, 409)

    def aprobar_sin_enrolar(self):
        self.exp = servicio.transicionar(self.exp, "validar_identidad", self.verificador, datos=VALIDACION)

    def test_reenrolar_reemplaza(self):
        self.enrolar(muestra={"tipo": "simulada", "token": "otro"})
        self.enrolar()
        self.assertEqual(Enrolamiento.objects.filter(activo=True).count(), 1)
        self.assertEqual(Enrolamiento.objects.count(), 2)

    def test_sin_consentimiento_del_titular_no_se_enrola(self):
        from apps.cuentas.models import Consentimiento

        Consentimiento.objects.filter(documento=Consentimiento.Documento.BIOMETRIA).delete()
        self.assertFalse(self.v.get(f"/api/expedientes/{self.exp.id}/biometria/").json()["consentimiento"])
        r = self.enrolar()
        self.assertEqual(r.status_code, 400)
        self.assertIn("datos biométricos", r.json()["detail"])
        # aceptar exige marcarlo, y solo lo da el propio titular desde su sesión
        self.assertEqual(self.t.post("/api/expedientes/mio/consentimiento-biometrico/", {},
                                     content_type="application/json").status_code, 400)
        self.t.post("/api/expedientes/mio/consentimiento-biometrico/", {"acepto": True},
                    content_type="application/json")
        self.assertTrue(self.t.get("/api/expedientes/mio/").json()["consentimiento_biometrico"])
        self.assertEqual(self.enrolar().status_code, 201)

    def test_suplantacion_da_de_baja_la_biometria(self):
        self.enrolar()
        servicio.transicionar(self.exp, "rechazar", self.verificador, motivo="No es la persona de la credencial",
                              datos={"suplantacion": True})
        self.assertFalse(Enrolamiento.objects.filter(activo=True).exists())
        self.assertEqual(Enrolamiento.objects.count(), 1)  # se conserva inactiva para la auditoría

    # ------------------------------------------------------------------------------------------ validar

    def test_validar_exige_biometria_y_evidencia_del_documento(self):
        with self.assertRaises(ErrorExpediente) as e:
            servicio.transicionar(self.exp, "validar_identidad", self.verificador, datos=VALIDACION)
        self.assertIn("huella o un iris", str(e.exception))
        self.enrolar(modalidad="FACE", posicion="FRONTAL")  # el rostro no basta
        with self.assertRaises(ErrorExpediente):
            servicio.transicionar(self.exp, "validar_identidad", self.verificador, datos=VALIDACION)
        self.enrolar()
        for cambio in ({"ultimos_digitos": ""}, {"vigencia": 2001}, {"huella_escaneo": "no-es-hex"}):
            with self.subTest(cambio), self.assertRaises(ErrorExpediente):
                servicio.transicionar(self.exp, "validar_identidad", self.verificador, datos={**VALIDACION, **cambio})
        exp = servicio.transicionar(self.exp, "validar_identidad", self.verificador,
                                    datos={**VALIDACION, "huella_escaneo": "a" * 64})
        datos = exp.eventos.get(accion="validar_identidad").datos
        self.assertEqual(datos["ultimos_digitos"], "4821")
        self.assertEqual(datos["biometria"], ["FACE:FRONTAL", "FINGERPRINT:INDICE_DERECHO"])

    # ------------------------------------------------------------------------------------------ ventanilla

    def test_camino_feliz_en_ventanilla(self):
        self.aprobar()
        lista = self.o.get("/api/ventanilla/").json()
        self.assertEqual(len(lista), 1)
        self.assertTrue(lista[0]["puede_emitir"])
        comp = self.comparar()
        self.assertEqual(comp.json()["resultado"], "COINCIDE")
        r = self.emitir(comp.json()["id"])
        self.assertEqual(r.status_code, 201, r.content)
        self.exp.refresh_from_db()
        self.assertEqual(self.exp.estado, Estado.CERTIFICADO_EMITIDO)
        # el .cer de la respuesta lleva la llave pública del .key que generó el navegador
        emitido = x509.load_der_x509_certificate(base64.b64decode(r.json()["cer_b64"]))
        llave = serialization.load_der_private_key(base64.b64decode("".join(LLAVE_B64)), password=CONTRASENA_LLAVE)
        self.assertEqual(emitido.public_key().public_numbers(), llave.public_key().public_numbers())
        ventanilla = self.exp.eventos.get(accion="emitir").datos["ventanilla"]
        self.assertEqual(ventanilla["oficial"], "90004")
        self.assertEqual(ventanilla["modalidad"], "FINGERPRINT")

    def test_huella_ajena_no_autoriza(self):
        self.aprobar()
        comp = self.comparar(AJENA).json()
        self.assertEqual(comp["resultado"], "NO_COINCIDE")
        self.assertEqual(self.emitir(comp["id"]).status_code, 403)
        self.assertFalse(Certificado.objects.exists())

    def test_tres_fallos_bloquean_la_ventanilla(self):
        self.aprobar()
        for _ in range(3):
            self.assertEqual(self.comparar(AJENA).status_code, 200)
        self.assertEqual(self.comparar().status_code, 429)

    def test_rostro_no_autoriza(self):
        self.enrolar(modalidad="FACE", posicion="FRONTAL")
        self.aprobar()
        self.assertEqual(self.comparar(modalidad="FACE", posicion="FRONTAL").status_code, 400)

    def test_comprobacion_reusada_vencida_o_de_otro_oficial(self):
        self.aprobar()
        otro = personal("90006", OFICIAL_EMISION)
        comp = self.comparar().json()["id"]
        self.assertEqual(self.emitir(comp, cliente=entrar(otro)).status_code, 403)
        Comprobacion.objects.filter(pk=comp).update(vence=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.emitir(comp).status_code, 403)
        comp = self.comparar().json()["id"]
        self.assertEqual(self.emitir(comp).status_code, 201)
        self.assertEqual(self.emitir(comp).status_code, 409)  # ya emitido: ni el expediente ni la comprobación

    def test_sin_comprobacion_no_hay_firma(self):
        self.aprobar()
        r = self.emitir("00000000-0000-0000-0000-000000000000")
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Certificado.objects.exists())

    def test_quien_verifico_o_aprobo_no_entrega(self):
        self.aprobar()
        for u in (self.verificador, self.aprobador):
            u.groups.add(Group.objects.get(name=OFICIAL_EMISION))
            with self.subTest(u.username):
                self.assertEqual(self.comparar(cliente=entrar(u)).status_code, 403)

    def test_falla_de_la_ac_libera_la_comprobacion(self):
        self.aprobar()
        comp = self.comparar().json()["id"]
        r = self.o.post(f"/api/ventanilla/{self.exp.id}/certificado/", {"csr": "no es una CSR", "comprobacion": comp},
                        content_type="application/json")
        self.assertGreaterEqual(r.status_code, 400)
        self.assertIsNone(Comprobacion.objects.get(pk=comp).usada)
        self.assertEqual(self.emitir(comp).status_code, 201)

    # ------------------------------------------------------------------------------------------ titular

    def test_autoservicio_cerrado_sin_contar_como_intento_fallido(self):
        self.aprobar()
        titular = Client()
        titular.post("/api/cuentas/login/", {"numero_empleado": "10002", "contrasena": CONTRASENA},
                     content_type="application/json")
        r = titular.post("/api/expedientes/mio/certificado/", {"csr": CSR_PEM, "contrasena": "equivocada"},
                         content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertIn("ventanilla", r.json()["detail"])
        self.titular.refresh_from_db()
        self.assertEqual(self.titular.intentos_fallidos, 0)
        self.assertTrue(titular.get("/api/expedientes/mio/").json()["emision_presencial"])

    def test_la_contrasena_de_la_llave_no_tiene_por_donde_llegar(self):
        self.assertEqual(set(EmisionSerializer().fields), {"csr", "comprobacion"})
