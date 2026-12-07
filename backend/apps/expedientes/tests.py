import time

import pyotp
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import Client, TestCase

from apps.auditoria.servicio import verificar
from apps.cuentas.models import Usuario
from apps.cuentas.roles import ADMIN, APROBADOR, AUDITOR, TITULAR, VERIFICADOR
from apps.expedientes import servicio
from apps.expedientes.models import Estado, EventoExpediente, Expediente
from apps.expedientes.servicio import REGLAS, ErrorExpediente

CONTRASENA = "Tramite-Seguro-2026"
VALIDACION = {"identificacion": "INE", "vigente": True, "coincide_foto": True, "coincide_datos": True}
E = Estado


def crear(numero, *roles):
    u = Usuario.objects.create_user(numero, password=CONTRASENA, first_name=f"Persona {numero}",
                                    totp_secreto=pyotp.random_base32(), totp_confirmado=True)
    u.groups.set(Group.objects.filter(name__in=roles))
    return u


class MaquinaDeEstadosTests(TestCase):
    """Directo contra el servicio: la tabla REGLAS es la política."""

    def setUp(self):
        self.titular = crear("10002", TITULAR)
        self.verificador = crear("90002", VERIFICADOR)
        self.aprobador = crear("90003", APROBADOR)
        self.exp = servicio.abrir(self.titular)

    def avanzar(self, *acciones):
        actores = {"enviar": self.titular, "validar_identidad": self.verificador, "aprobar": self.aprobador,
                   "emitir": None}
        for a in acciones:
            datos = VALIDACION if a == "validar_identidad" else None
            self.exp = servicio.transicionar(self.exp, a, actores[a], datos=datos)
        return self.exp

    def test_camino_feliz_completo(self):
        self.avanzar("enviar", "validar_identidad", "aprobar", "emitir")
        self.assertEqual(self.exp.estado, E.CERTIFICADO_EMITIDO)
        self.assertEqual(self.exp.verificador, self.verificador)
        self.assertEqual(self.exp.aprobador, self.aprobador)
        acciones = list(self.exp.eventos.values_list("accion", flat=True))
        self.assertEqual(acciones, ["abrir", "enviar", "validar_identidad", "aprobar", "emitir"])
        self.assertTrue(verificar()["ok"])

    def test_transiciones_que_no_estan_en_la_tabla(self):
        prohibidas = [("aprobar", self.aprobador), ("emitir", None), ("validar_identidad", self.verificador),
                      ("revocar", self.aprobador)]
        for accion, actor in prohibidas:
            with self.subTest(accion), self.assertRaises(ErrorExpediente) as e:
                servicio.transicionar(self.exp, accion, actor, datos=VALIDACION, motivo="motivo suficiente")
            self.assertEqual(e.exception.codigo, 409)
        self.exp.refresh_from_db()
        self.assertEqual(self.exp.estado, E.REGISTRADO)

    def test_cada_regla_tiene_estados_validos(self):
        for r in REGLAS:
            self.assertIn(r.desde, E.values)
            self.assertIn(r.hacia, E.values)

    def test_solo_el_propio_titular_envia(self):
        otro = crear("10009", TITULAR)
        with self.assertRaises(ErrorExpediente) as e:
            servicio.transicionar(self.exp, "enviar", otro)
        self.assertEqual(e.exception.codigo, 403)
        with self.assertRaises(ErrorExpediente):
            servicio.transicionar(self.exp, "enviar", self.verificador)

    def test_rol_equivocado(self):
        self.avanzar("enviar")
        with self.assertRaises(ErrorExpediente) as e:
            servicio.transicionar(self.exp, "validar_identidad", self.aprobador, datos=VALIDACION)
        self.assertEqual(e.exception.codigo, 403)

    def test_nadie_resuelve_su_propio_expediente(self):
        self.titular.groups.add(Group.objects.get(name=VERIFICADOR))
        self.avanzar("enviar")
        with self.assertRaises(ErrorExpediente) as e:
            servicio.transicionar(self.exp, "validar_identidad", self.titular, datos=VALIDACION)
        self.assertIn("propio", str(e.exception))

    def test_quien_valida_no_aprueba(self):
        doble = crear("90004", VERIFICADOR, APROBADOR)
        self.avanzar("enviar")
        self.exp = servicio.transicionar(self.exp, "validar_identidad", doble, datos=VALIDACION)
        self.assertNotIn("aprobar", servicio.acciones_disponibles(self.exp, doble))
        with self.assertRaises(ErrorExpediente) as e:
            servicio.transicionar(self.exp, "aprobar", doble)
        self.assertEqual(e.exception.codigo, 403)
        servicio.transicionar(self.exp, "aprobar", self.aprobador)

    def test_validacion_exige_todo_lo_revisado(self):
        self.avanzar("enviar")
        malos = [{}, {**VALIDACION, "identificacion": "CREDENCIAL_GIMNASIO"}, {**VALIDACION, "coincide_foto": False},
                 {**VALIDACION, "vigente": "si"}]
        for datos in malos:
            with self.subTest(datos), self.assertRaises(ErrorExpediente):
                servicio.transicionar(self.exp, "validar_identidad", self.verificador, datos=datos)

    def test_no_se_guarda_el_numero_de_la_identificacion(self):
        self.avanzar("enviar")
        exp = servicio.transicionar(self.exp, "validar_identidad", self.verificador,
                                    datos={**VALIDACION, "folio": "IDMEX123456789"})
        ev = exp.eventos.get(accion="validar_identidad")
        self.assertNotIn("folio", ev.datos)
        self.assertEqual(ev.datos["metodo"], "PRESENCIAL")

    def test_correccion_y_reenvio(self):
        self.avanzar("enviar")
        with self.assertRaises(ErrorExpediente) as e:
            servicio.transicionar(self.exp, "pedir_correccion", self.verificador, motivo="corto")
        self.assertEqual(e.exception.codigo, 400)
        self.exp = servicio.transicionar(self.exp, "pedir_correccion", self.verificador,
                                         motivo="El segundo apellido no coincide con la INE")
        self.assertEqual(self.exp.estado, E.PENDIENTE_DE_CORRECCION)
        self.assertTrue(servicio.datos_editables(self.titular))
        self.avanzar("enviar")
        self.assertEqual(self.exp.estado, E.EN_REVISION)
        self.assertEqual(self.exp.motivo, "")

    def test_correccion_desde_validada_borra_al_verificador(self):
        self.avanzar("enviar", "validar_identidad")
        self.exp = servicio.transicionar(self.exp, "pedir_correccion", self.aprobador,
                                         motivo="La CURP capturada tiene un dígito distinto")
        self.assertIsNone(self.exp.verificador)

    def test_un_solo_expediente_abierto_y_nuevo_tras_rechazo(self):
        with self.assertRaises(ErrorExpediente):
            servicio.abrir(self.titular)
        self.avanzar("enviar")
        servicio.transicionar(self.exp, "rechazar", self.verificador, motivo="No se presentó con identificación")
        nuevo = servicio.abrir(self.titular)
        self.assertEqual(nuevo.estado, E.REGISTRADO)
        self.assertEqual(Expediente.objects.filter(titular=self.titular).count(), 2)

    def test_suplantacion_libera_numero_y_curp(self):
        self.titular.curp = "MEOR800101MDFNRS09"
        self.titular.save()
        self.avanzar("enviar")
        servicio.transicionar(self.exp, "rechazar", self.verificador, datos={"suplantacion": True},
                              motivo="La persona que se presentó no es la titular del número")
        self.titular.refresh_from_db()
        self.assertFalse(self.titular.is_active)
        self.assertIsNone(self.titular.curp)
        self.assertTrue(self.titular.username.startswith("10002~"))
        self.assertFalse(Usuario.objects.filter(username="10002").exists())
        ev = self.exp.eventos.get(accion="rechazar")
        self.assertEqual(ev.datos["numero_original"], "10002")

    def test_datos_congelados_en_revision(self):
        self.avanzar("enviar")
        with self.assertRaises(ErrorExpediente):
            servicio.actualizar_datos(self.titular, {"first_name": "Otra"})

    def test_eventos_de_solo_insercion(self):
        ev = EventoExpediente.objects.first()
        ev.motivo = "alterado"
        with self.assertRaises(ValueError):
            ev.save()
        with self.assertRaises(ValueError):
            ev.delete()


class ApiTests(TestCase):
    def setUp(self):
        cache.clear()

    def entrar(self, u):
        c = Client()
        r = c.post("/api/cuentas/login/", {"numero_empleado": u.username, "contrasena": CONTRASENA},
                   content_type="application/json")
        if r.json().get("requiere_totp"):
            r = c.post("/api/cuentas/totp/verificar/", {"codigo": pyotp.TOTP(u.totp_secreto).at(time.time())},
                       content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        return c

    def test_registro_abre_el_tramite(self):
        c = Client()
        r = c.post("/api/cuentas/registro/", {
            "numero_empleado": "10002", "curp": "MEOR800101MDFNRS09", "nombre": "Rosa", "apellido_paterno": "Méndez",
            "correo": "rosa@pruebas.local", "contrasena": CONTRASENA, "acepto_aviso": True,
        }, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        r = c.get("/api/expedientes/mio/").json()
        self.assertEqual(r["expediente"]["estado"], E.REGISTRADO)
        self.assertEqual(r["expediente"]["acciones"], ["enviar"])
        self.assertTrue(r["datos_editables"])

    def test_flujo_por_api(self):
        titular = crear("10002", TITULAR)
        servicio.abrir(titular)
        ct, cv, ca = self.entrar(titular), self.entrar(crear("90002", VERIFICADOR)), self.entrar(crear("90003",
                                                                                                     APROBADOR))
        r = ct.put("/api/expedientes/mio/datos/", {"apellido_materno": "Ortiz", "curp": "meor800101mdfnrs09"},
                   content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["curp"], "MEOR800101MDFNRS09")
        self.assertEqual(ct.post("/api/expedientes/mio/enviar/").status_code, 200)
        self.assertEqual(ct.put("/api/expedientes/mio/datos/", {"nombre": "Otra"},
                                content_type="application/json").status_code, 409)

        bandeja = cv.get("/api/expedientes/?estado=EN_REVISION").json()["expedientes"]
        self.assertEqual(len(bandeja), 1)
        exp_id = bandeja[0]["id"]
        # En el orden de REGLAS: la acción principal primero (así se pintan los botones)
        self.assertEqual(bandeja[0]["acciones"], ["validar_identidad", "pedir_correccion", "rechazar"])
        r = cv.post(f"/api/expedientes/{exp_id}/transicion/", {"accion": "validar_identidad", "datos": VALIDACION},
                    content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        r = ca.post(f"/api/expedientes/{exp_id}/transicion/", {"accion": "aprobar"}, content_type="application/json")
        self.assertEqual(r.json()["estado"], E.APROBADO)
        self.assertEqual(ct.get("/api/expedientes/mio/").json()["expediente"]["estado"], E.APROBADO)

    def test_permisos(self):
        titular = crear("10002", TITULAR)
        exp = servicio.abrir(titular)
        ct = self.entrar(titular)
        self.assertEqual(ct.get("/api/expedientes/").status_code, 403)
        self.assertEqual(ct.post(f"/api/expedientes/{exp.id}/transicion/", {"accion": "aprobar"},
                                 content_type="application/json").status_code, 403)
        auditor = self.entrar(crear("90005", AUDITOR))
        self.assertEqual(auditor.get(f"/api/expedientes/{exp.id}/").status_code, 200)
        self.assertEqual(auditor.post(f"/api/expedientes/{exp.id}/transicion/", {"accion": "rechazar"},
                                      content_type="application/json").status_code, 403)
        admin = self.entrar(crear("90001", ADMIN))
        self.assertEqual(admin.get("/api/expedientes/").status_code, 403)

    def test_emitir_no_se_pide_por_api(self):
        verificador = self.entrar(crear("90002", VERIFICADOR))
        exp = servicio.abrir(crear("10002", TITULAR))
        r = verificador.post(f"/api/expedientes/{exp.id}/transicion/", {"accion": "emitir"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_personal_abre_su_propio_tramite(self):
        verificador = crear("90002", VERIFICADOR)
        c = self.entrar(verificador)
        self.assertIsNone(c.get("/api/expedientes/mio/").json()["expediente"])
        self.assertEqual(c.post("/api/expedientes/mio/").status_code, 201)
        self.assertEqual(c.post("/api/expedientes/mio/").status_code, 409)
        self.assertIn(TITULAR, c.get("/api/cuentas/yo/").json()["roles"])
