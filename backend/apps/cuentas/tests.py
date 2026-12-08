import io
import time

import pyotp
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase
from django.utils import timezone

from apps.auditoria.models import Registro
from apps.auditoria.servicio import verificar
from apps.cuentas.models import Consentimiento, Usuario
from apps.cuentas.roles import ADMIN, APROBADOR, AUDITOR, TITULAR, VERIFICADOR

CONTRASENA = "Tramite-Seguro-2026"


def datos_registro(**cambios):
    datos = {"numero_empleado": "10002", "curp": "MEOR800101MDFNRS09", "nombre": "Rosa",
             "apellido_paterno": "Méndez", "apellido_materno": "Ortiz", "correo": "rosa@pruebas.local",
             "telefono": "5512345678", "contrasena": CONTRASENA, "acepto_aviso": True}
    datos.update(cambios)
    return datos


def crear(numero, *roles, totp=False):
    u = Usuario.objects.create_user(numero, password=CONTRASENA, first_name=f"Persona {numero}")
    u.groups.set(Group.objects.filter(name__in=roles))
    if totp:
        u.totp_secreto = pyotp.random_base32()
        u.totp_confirmado = True
        u.save()
    return u


def codigo(u, desfase=0):
    return pyotp.TOTP(u.totp_secreto).at(time.time() + desfase)


class Base(TestCase):
    def setUp(self):
        cache.clear()  # los límites por minuto viven en la caché y se arrastran entre pruebas

    def login(self, numero, contrasena=CONTRASENA, cliente=None):
        return (cliente or self.client).post("/api/cuentas/login/", {"numero_empleado": numero,
                                                                     "contrasena": contrasena},
                                             content_type="application/json")

    def entrar_personal(self, u, cliente=None):
        cliente = cliente or self.client
        r = self.login(u.username, cliente=cliente)
        self.assertTrue(r.json()["requiere_totp"])
        r = cliente.post("/api/cuentas/totp/verificar/", {"codigo": codigo(u)}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        return r


class RegistroTests(Base):
    def test_registro_crea_titular_con_sesion_y_consentimiento(self):
        r = self.client.post("/api/cuentas/registro/", datos_registro(), content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["perfil"]["roles"], [TITULAR])
        self.assertEqual(r.json()["perfil"]["nombre_completo"], "Rosa Méndez Ortiz")
        u = Usuario.objects.get(username="10002")
        self.assertEqual(u.curp, "MEOR800101MDFNRS09")
        self.assertTrue(Consentimiento.objects.filter(usuario=u, documento="AVISO_PRIVACIDAD").exists())
        self.assertEqual(self.client.get("/api/cuentas/yo/").json()["numero_empleado"], "10002")

    def test_curp_en_minusculas_se_normaliza(self):
        r = self.client.post("/api/cuentas/registro/", datos_registro(curp="meor800101mdfnrs09"),
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)

    def test_rechazos_de_validacion(self):
        casos = {"curp": datos_registro(curp="NOESUNACURP"),
                 "acepto_aviso": datos_registro(acepto_aviso=False),
                 "contrasena": datos_registro(contrasena="12345678"),
                 "numero_empleado": datos_registro(numero_empleado="10 002"),
                 "telefono": datos_registro(telefono="12ab")}
        for campo, datos in casos.items():
            with self.subTest(campo):
                r = self.client.post("/api/cuentas/registro/", datos, content_type="application/json")
                self.assertEqual(r.status_code, 400)
                self.assertIn(campo, r.json())
        self.assertFalse(Usuario.objects.exists())

    def test_duplicados_dicen_que_hacer(self):
        self.client.post("/api/cuentas/registro/", datos_registro(), content_type="application/json")
        otro = Client()
        r = otro.post("/api/cuentas/registro/", datos_registro(curp="MEOR800101MDFNRS08"),
                      content_type="application/json")
        self.assertEqual(r.status_code, 409)
        self.assertIn("verificador", r.json()["detail"])
        r = otro.post("/api/cuentas/registro/", datos_registro(numero_empleado="10003"),
                      content_type="application/json")
        self.assertEqual(r.status_code, 409)

    def test_la_contrasena_nunca_va_a_la_bitacora(self):
        self.client.post("/api/cuentas/registro/", datos_registro(), content_type="application/json")
        self.login("10002", "otra-equivocada")
        for reg in Registro.objects.all():
            self.assertNotIn(CONTRASENA, str(reg.contenido()))
            self.assertNotIn("otra-equivocada", str(reg.contenido()))


class AccesoTitularTests(Base):
    def test_login_logout(self):
        crear("10002", TITULAR)
        r = self.login("10002")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["perfil"]["mfa"])
        self.assertEqual(self.client.post("/api/cuentas/logout/").status_code, 204)
        self.assertEqual(self.client.get("/api/cuentas/yo/").status_code, 403)

    def test_mismo_mensaje_si_no_existe_o_contrasena_mala(self):
        crear("10002", TITULAR)
        a, b = self.login("10002", "mala-mala-mala"), self.login("99999")
        self.assertEqual(a.status_code, 401)
        self.assertEqual(a.json(), b.json())

    def test_bloqueo_tras_5_fallos_aun_con_la_contrasena_correcta(self):
        crear("10002", TITULAR)
        for _ in range(5):
            self.login("10002", "mala-mala-mala")
        self.assertEqual(self.login("10002").status_code, 401)
        self.assertTrue(Registro.objects.filter(accion="acceso.bloqueado").exists())

    def test_sesion_rota_al_iniciar(self):
        crear("10002", TITULAR)
        self.client.get("/api/cuentas/csrf/")
        antes = self.client.cookies.get("sessionid")
        self.login("10002")
        self.assertNotEqual(antes and antes.value, self.client.cookies["sessionid"].value)

    def test_login_exige_csrf(self):
        crear("10002", TITULAR)
        estricto = Client(enforce_csrf_checks=True)
        self.assertEqual(self.login("10002", cliente=estricto).status_code, 403)
        estricto.get("/api/cuentas/csrf/")
        token = estricto.cookies["csrftoken"].value
        r = estricto.post("/api/cuentas/login/", {"numero_empleado": "10002", "contrasena": CONTRASENA},
                          content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 200)

    def test_cambiar_contrasena(self):
        crear("10002", TITULAR)
        self.login("10002")
        r = self.client.post("/api/cuentas/contrasena/", {"actual": "mala-mala-mala", "nueva": "Otra-Segura-2027"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/cuentas/contrasena/", {"actual": CONTRASENA, "nueva": "Otra-Segura-2027"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(self.client.get("/api/cuentas/yo/").status_code, 200)  # la sesión sigue
        self.client.post("/api/cuentas/logout/")
        self.assertEqual(self.login("10002", "Otra-Segura-2027").status_code, 200)


class AccesoPersonalTests(Base):
    def test_sin_totp_no_hay_sesion(self):
        crear("90001", ADMIN, totp=True)
        r = self.login("90001")
        self.assertEqual(r.json(), {"requiere_totp": True, "requiere_alta_totp": False})
        self.assertEqual(self.client.get("/api/cuentas/yo/").status_code, 403)

    def test_alta_de_totp_en_el_primer_ingreso(self):
        crear("90001", VERIFICADOR)
        self.assertTrue(self.login("90001").json()["requiere_alta_totp"])
        r = self.client.post("/api/cuentas/totp/alta/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["uri"].startswith("otpauth://totp/"))
        u = Usuario.objects.get(username="90001")
        r = self.client.post("/api/cuentas/totp/verificar/", {"codigo": codigo(u)}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["perfil"]["mfa"])
        u.refresh_from_db()
        self.assertTrue(u.totp_confirmado)
        # ya confirmado: no se puede volver a dar de alta (robaría el factor)
        self.client.post("/api/cuentas/logout/")
        self.login("90001")
        self.assertEqual(self.client.post("/api/cuentas/totp/alta/").status_code, 409)

    def test_codigo_reusado_se_rechaza(self):
        u = crear("90001", ADMIN, totp=True)
        c = codigo(u)
        self.login("90001")
        self.assertEqual(self.client.post("/api/cuentas/totp/verificar/", {"codigo": c},
                                          content_type="application/json").status_code, 200)
        otro = Client()
        self.login("90001", cliente=otro)
        self.assertEqual(otro.post("/api/cuentas/totp/verificar/", {"codigo": c},
                                   content_type="application/json").status_code, 401)

    def test_verificar_sin_pasar_por_la_contrasena(self):
        u = crear("90001", ADMIN, totp=True)
        r = self.client.post("/api/cuentas/totp/verificar/", {"codigo": codigo(u)}, content_type="application/json")
        self.assertEqual(r.status_code, 401)

    def test_codigos_malos_bloquean(self):
        u = crear("90001", ADMIN, totp=True)
        self.login("90001")
        for _ in range(5):
            self.client.post("/api/cuentas/totp/verificar/", {"codigo": "000000"}, content_type="application/json")
        r = self.client.post("/api/cuentas/totp/verificar/", {"codigo": codigo(u)}, content_type="application/json")
        self.assertEqual(r.status_code, 401)

    def test_rol_dado_a_media_sesion_exige_volver_a_entrar_con_totp(self):
        u = crear("10002", TITULAR)
        self.login("10002")
        u.groups.add(Group.objects.get(name=ADMIN))
        r = self.client.get("/api/cuentas/personal/")
        self.assertEqual(r.status_code, 403)
        self.assertIn("TOTP", r.json()["detail"])


class RolesTests(Base):
    def setUp(self):
        super().setUp()
        self.admin = crear("90001", ADMIN, totp=True)
        self.entrar_personal(self.admin)

    def poner(self, numero, roles):
        return self.client.put(f"/api/cuentas/personal/{numero}/roles/", {"roles": roles},
                               content_type="application/json")

    def test_asigna_y_quita_roles_sin_tocar_titular(self):
        crear("10002", TITULAR)
        r = self.poner("10002", [VERIFICADOR, AUDITOR])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["roles"], [AUDITOR, TITULAR, VERIFICADOR])
        self.assertEqual(self.poner("10002", []).json()["roles"], [TITULAR])
        self.assertEqual(Registro.objects.filter(accion="usuario.roles").count(), 2)

    def test_reglas(self):
        crear("10002", TITULAR)
        self.assertEqual(self.poner("10002", [ADMIN, APROBADOR]).status_code, 400)
        self.assertEqual(self.poner("10002", [TITULAR]).status_code, 400)
        self.assertEqual(self.poner("10002", ["DIOS"]).status_code, 400)
        self.assertEqual(self.poner("90001", [AUDITOR]).status_code, 403)  # los propios
        self.assertEqual(self.poner("77777", [AUDITOR]).status_code, 404)

    def test_solo_admin(self):
        crear("10002", TITULAR)
        verificador = crear("90002", VERIFICADOR, totp=True)
        otro = Client()
        self.entrar_personal(verificador, cliente=otro)
        self.assertEqual(otro.get("/api/cuentas/personal/").status_code, 403)
        self.assertEqual(self.client.get("/api/cuentas/personal/?q=1000").json()["cuentas"][0]["numero_empleado"],
                         "10002")


class RecuperarAccesoTests(Base):
    def setUp(self):
        super().setUp()
        self.admin = crear("90001", ADMIN, totp=True)
        self.entrar_personal(self.admin)

    def accion(self, numero, accion):
        return self.client.post(f"/api/cuentas/personal/{numero}/{accion}/")

    def test_contrasena_temporal_obliga_a_cambiarla(self):
        crear("10002", TITULAR)
        r = self.accion("10002", "restablecer-contrasena")
        self.assertEqual(r.status_code, 200, r.content)
        temporal = r.json()["temporal"]
        self.assertTrue(r.json()["temporal"])
        otro = Client()
        self.assertEqual(self.login("10002", cliente=otro).status_code, 401)  # la anterior ya no sirve
        r = self.login("10002", temporal, cliente=otro)
        self.assertEqual(r.json(), {"requiere_cambio_contrasena": True})
        self.assertEqual(otro.get("/api/cuentas/yo/").status_code, 403)  # todavía sin sesión
        r = otro.post("/api/cuentas/contrasena/temporal/", {"nueva": temporal}, content_type="application/json")
        self.assertEqual(r.status_code, 400)  # igual a la temporal
        r = otro.post("/api/cuentas/contrasena/temporal/", {"nueva": "Mi-Nueva-Segura-27"},
                      content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("perfil", r.json())
        self.assertFalse(Usuario.objects.get(username="10002").debe_cambiar_contrasena)
        # la temporal nunca va a la bitácora
        for reg in Registro.objects.all():
            self.assertNotIn(temporal, str(reg.contenido()))

    def test_personal_cambia_la_temporal_y_sigue_al_totp(self):
        verificador = crear("90002", VERIFICADOR, totp=True)
        temporal = self.accion("90002", "restablecer-contrasena").json()["temporal"]
        otro = Client()
        self.login("90002", temporal, cliente=otro)
        # el pendiente de cambio no sirve para el TOTP
        r = otro.post("/api/cuentas/totp/verificar/", {"codigo": codigo(verificador)}, content_type="application/json")
        self.assertEqual(r.status_code, 401)
        r = otro.post("/api/cuentas/contrasena/temporal/", {"nueva": "Mi-Nueva-Segura-27"},
                      content_type="application/json")
        self.assertEqual(r.json(), {"requiere_totp": True, "requiere_alta_totp": False})

    def test_temporal_vencida(self):
        crear("10002", TITULAR)
        temporal = self.accion("10002", "restablecer-contrasena").json()["temporal"]
        Usuario.objects.filter(username="10002").update(contrasena_temporal_vence=timezone.now())
        r = self.login("10002", temporal, cliente=Client())
        self.assertEqual(r.status_code, 401)
        self.assertIn("venció", r.json()["detail"])

    def test_restablecer_totp_y_desbloquear(self):
        verificador = crear("90002", VERIFICADOR, totp=True)
        self.assertEqual(self.accion("90002", "restablecer-totp").status_code, 200)
        verificador.refresh_from_db()
        self.assertFalse(verificador.totp_confirmado)
        self.assertTrue(self.login("90002", cliente=Client()).json()["requiere_alta_totp"])
        crear("10002", TITULAR)
        self.assertEqual(self.accion("10002", "restablecer-totp").status_code, 409)  # un titular no usa TOTP
        Usuario.objects.filter(username="10002").update(intentos_fallidos=0,
                                                         bloqueado_hasta="2999-01-01T00:00:00Z")
        self.assertEqual(self.accion("10002", "desbloquear").status_code, 200)
        self.assertEqual(self.login("10002", cliente=Client()).status_code, 200)

    def test_desactivar_corta_el_acceso(self):
        crear("10002", TITULAR)
        titular = Client()
        self.login("10002", cliente=titular)
        self.assertEqual(self.accion("10002", "desactivar").status_code, 200)
        self.assertEqual(titular.get("/api/cuentas/yo/").status_code, 403)  # la sesión abierta deja de servir
        self.assertEqual(self.login("10002", cliente=Client()).status_code, 401)
        self.accion("10002", "activar")
        self.assertEqual(self.login("10002", cliente=Client()).status_code, 200)

    def test_nunca_sobre_si_mismo_y_solo_admin(self):
        for accion in ("restablecer-contrasena", "restablecer-totp", "desactivar"):
            with self.subTest(accion):
                self.assertEqual(self.accion("90001", accion).status_code, 403)
        crear("10002", TITULAR)
        verificador = crear("90002", VERIFICADOR, totp=True)
        otro = Client()
        self.entrar_personal(verificador, cliente=otro)
        self.assertEqual(otro.post("/api/cuentas/personal/10002/restablecer-contrasena/").status_code, 403)


class DatosDemoTests(Base):
    def test_datos_demo_y_codigo_totp(self):
        call_command("datos_demo", stdout=io.StringIO())
        call_command("datos_demo", stdout=io.StringIO())  # repetirlo no duplica
        self.assertEqual(Usuario.objects.filter(username__in=["90001", "90002", "90003", "90005"]).count(), 4)
        salida = io.StringIO()
        call_command("codigo_totp", "90002", stdout=salida)
        codigo_cmd = salida.getvalue().strip()
        self.assertTrue(codigo_cmd.isdigit() and len(codigo_cmd) == 6)
        # con ese código se entra de verdad
        r = self.login("90002", "Pruebas-LLAVE-2026")
        self.assertTrue(r.json()["requiere_totp"])
        r = self.client.post("/api/cuentas/totp/verificar/", {"codigo": codigo_cmd}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_en_el_servidor_no_existen(self):
        """El servidor del piloto es PRUEBAS (AC de laboratorio) pero con DJANGO_DEBUG=0: sin herramientas."""
        from django.conf import settings
        from django.core.management.base import CommandError
        from django.test import override_settings

        servidor = {**settings.LLAVE, "ENTORNO": "PRUEBAS", "HERRAMIENTAS_PRUEBA": False}
        with override_settings(LLAVE=servidor):
            for comando in (("datos_demo",), ("codigo_totp", "90002"),
                            ("emitir_laboratorio", "90002", "--csr", "x.csr", "--salida", "x.cer")):
                with self.subTest(comando[0]), self.assertRaises(CommandError) as e:
                    call_command(*comando, stdout=io.StringIO())
                self.assertIn("DJANGO_DEBUG=1", str(e.exception))
        self.assertFalse(Usuario.objects.filter(username="90001").exists())  # no creó nada


class ComandoYBitacoraTests(Base):
    def test_crear_personal(self):
        call_command("crear_personal", "90009", "--nombre", "Ana", "--roles", "admin", "--contrasena", CONTRASENA,
                     stdout=io.StringIO())
        u = Usuario.objects.get(username="90009")
        self.assertEqual([g.name for g in u.groups.all()], [ADMIN])

    def test_bitacora_detecta_alteracion(self):
        crear("10002", TITULAR)
        self.login("10002")
        self.login("10002", "mala-mala-mala")
        self.assertTrue(verificar()["ok"])
        Registro.objects.filter(accion="acceso.fallido").update(actor="otro")
        resultado = verificar()
        self.assertFalse(resultado["ok"])
        self.assertIn("alterado", resultado["motivo"])
