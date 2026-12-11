"""Máquina de estados del expediente. TODA transición pasa por `transicionar`, que aplica la tabla REGLAS.

    REGISTRADO ──enviar──► EN_REVISION ──validar_identidad──► IDENTIDAD_VALIDADA ──aprobar──► APROBADO
         ▲                   │    │                                │    │                       │ emitir (fase 6)
         └─enviar── PENDIENTE_DE_CORRECCION ◄─pedir_correccion─────┘    │                       ▼
                             │                                          │              CERTIFICADO_EMITIDO
                             └──────rechazar──► RECHAZADO ◄──rechazar───┘                       │ revocar
                                                                                                ▼
                                                                                    CERTIFICADO_REVOCADO

Lo que no está en REGLAS no se puede hacer. Además:
- Nadie actúa como personal sobre su PROPIO expediente.
- Quien validó la identidad no puede aprobar la emisión (dos personas distintas).
"""

import secrets
from dataclasses import dataclass

from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction

from apps.auditoria.servicio import ip_de, registrar
from apps.cuentas.models import Usuario
from apps.cuentas.roles import APROBADOR, TITULAR, VERIFICADOR, tiene_rol

from .models import EDITABLES, FINALES, Estado, EventoExpediente, Expediente

E = Estado

# Quién puede disparar una regla además de los roles de personal
PROPIO_TITULAR = "propio_titular"
SISTEMA = "sistema"

# Identificaciones que el verificador acepta en persona (no se guarda su número: minimización)
IDENTIFICACIONES = {"INE", "PASAPORTE", "CEDULA_PROFESIONAL", "CARTILLA_MILITAR"}


@dataclass(frozen=True)
class Regla:
    accion: str
    desde: str
    hacia: str
    quien: frozenset
    motivo: bool = False


REGLAS = [
    Regla("enviar", E.REGISTRADO, E.EN_REVISION, frozenset({PROPIO_TITULAR})),
    Regla("enviar", E.PENDIENTE_DE_CORRECCION, E.EN_REVISION, frozenset({PROPIO_TITULAR})),
    Regla("validar_identidad", E.EN_REVISION, E.IDENTIDAD_VALIDADA, frozenset({VERIFICADOR})),
    Regla("pedir_correccion", E.EN_REVISION, E.PENDIENTE_DE_CORRECCION, frozenset({VERIFICADOR}), motivo=True),
    Regla("pedir_correccion", E.IDENTIDAD_VALIDADA, E.PENDIENTE_DE_CORRECCION, frozenset({APROBADOR}), motivo=True),
    Regla("rechazar", E.EN_REVISION, E.RECHAZADO, frozenset({VERIFICADOR}), motivo=True),
    Regla("rechazar", E.IDENTIDAD_VALIDADA, E.RECHAZADO, frozenset({APROBADOR}), motivo=True),
    Regla("aprobar", E.IDENTIDAD_VALIDADA, E.APROBADO, frozenset({APROBADOR})),
    Regla("emitir", E.APROBADO, E.CERTIFICADO_EMITIDO, frozenset({SISTEMA})),
    # El titular puede revocar SU certificado (perdió la USB): no espera a nadie
    Regla("revocar", E.CERTIFICADO_EMITIDO, E.CERTIFICADO_REVOCADO, frozenset({APROBADOR, SISTEMA, PROPIO_TITULAR}),
          motivo=True),
    # Renovación con la llave vigente (servicio.renovar): solo la dispara el sistema tras comprobar la posesión
    Regla("renovar", E.REGISTRADO, E.CERTIFICADO_EMITIDO, frozenset({SISTEMA})),
]

# Motivos que puede elegir el titular (el aprobador puede usar todos los de pki.autoridad.MOTIVOS)
MOTIVOS_TITULAR = {
    "perdida_medio": "Pérdida de la memoria USB o del equipo con la llave",
    "robo": "Robo de la memoria USB o del equipo con la llave",
    "compromiso_llave": "Otra persona conoce o pudo usar la llave",
    "solicitud_titular": "El titular ya no necesita el certificado",
}

ACCIONES = sorted({r.accion for r in REGLAS})


class ErrorExpediente(Exception):
    def __init__(self, mensaje: str, codigo: int = 409):
        super().__init__(mensaje)
        self.codigo = codigo


def regla_para(accion: str, estado: str) -> Regla | None:
    return next((r for r in REGLAS if r.accion == accion and r.desde == estado), None)


def puede(regla: Regla, exp: Expediente, actor: Usuario | None) -> bool:
    if actor is None:
        return SISTEMA in regla.quien
    if PROPIO_TITULAR in regla.quien and actor.pk == exp.titular_id:
        return True
    roles_personal = regla.quien - {PROPIO_TITULAR, SISTEMA}
    return bool(roles_personal) and actor.pk != exp.titular_id and tiene_rol(actor, *roles_personal)


def acciones_disponibles(exp: Expediente, actor: Usuario | None) -> list[str]:
    """Para que el portal muestre solo los botones que el servidor va a aceptar."""
    disponibles = []
    for r in REGLAS:
        if r.desde == exp.estado and puede(r, exp, actor):
            if r.accion == "aprobar" and actor is not None and exp.verificador_id == actor.pk:
                continue
            disponibles.append(r.accion)
    return disponibles


# ============================================================================================ transiciones

@transaction.atomic
def transicionar(exp: Expediente, accion: str, actor: Usuario | None, *, motivo: str = "", datos: dict | None = None,
                 request=None) -> Expediente:
    exp = Expediente.objects.select_for_update().select_related("titular").get(pk=exp.pk)
    regla = regla_para(accion, exp.estado)
    if regla is None:
        raise ErrorExpediente(f"No se puede «{accion}» un expediente en {exp.estado}")
    if not puede(regla, exp, actor):
        if actor is not None and actor.pk == exp.titular_id and PROPIO_TITULAR not in regla.quien:
            raise ErrorExpediente("No puedes resolver tu propio expediente", 403)
        raise ErrorExpediente("No tienes permiso para esta acción", 403)
    motivo = (motivo or "").strip()
    if regla.motivo and len(motivo) < 10:
        raise ErrorExpediente("Escribe el motivo (al menos 10 caracteres): el titular lo va a leer", 400)
    datos = dict(datos or {})

    if accion == "validar_identidad":
        datos = _revisar_validacion(datos, exp)
        exp.verificador = actor
    elif accion == "aprobar":
        if exp.verificador_id == actor.pk:
            raise ErrorExpediente("Validaste la identidad de este titular: la emisión la aprueba otra persona", 403)
        exp.aprobador = actor
    elif accion == "pedir_correccion":
        exp.verificador, exp.aprobador = None, None  # al volver, se valida de nuevo y por quien toque
    elif accion == "rechazar" and datos.get("suplantacion"):
        datos = {"suplantacion": True, **_liberar_identificadores(exp.titular, actor, request)}
    elif accion == "revocar":
        # El expediente y el certificado se revocan JUNTOS: si solo cambiara el expediente, el OCSP seguiría
        # diciendo "good" y SIFE seguiría aceptando la firma.
        datos = _revocar_certificado_del_expediente(exp, datos, actor, request)

    anterior = exp.estado
    exp.estado = regla.hacia
    if regla.motivo:
        exp.motivo = motivo
    elif accion == "enviar":
        exp.motivo = ""
    exp.save()
    EventoExpediente.objects.create(expediente=exp, accion=accion, de=anterior, a=exp.estado, actor=actor,
                                    motivo=motivo, datos=datos, ip=ip_de(request))
    registrar(f"expediente.{accion}", actor=f"usuario:{actor.username}" if actor else "sistema", objeto=exp,
              request=request, datos={"de": anterior, "a": exp.estado, "titular": exp.titular.username})
    return exp


def _revocar_certificado_del_expediente(exp: Expediente, datos: dict, actor: Usuario | None, request) -> dict:
    from apps.pki import servicio as pki
    from apps.pki.autoridad import MOTIVOS
    from apps.pki.models import Certificado

    motivo = datos.get("motivo_revocacion")
    if motivo not in MOTIVOS:
        raise ErrorExpediente(f"Indica el motivo de revocación: {', '.join(sorted(MOTIVOS))}", 400)
    if actor is not None and actor.pk == exp.titular_id and motivo not in MOTIVOS_TITULAR:
        raise ErrorExpediente(f"Motivos que puedes elegir: {', '.join(MOTIVOS_TITULAR)}", 400)
    cert = Certificado.objects.filter(expediente=exp, estado=Certificado.Estado.VIGENTE).first()
    if cert is None:
        raise ErrorExpediente("Este expediente no tiene un certificado vigente que revocar")
    try:
        pki.revocar(cert, motivo, actor=f"usuario:{actor.username}" if actor else "sistema", request=request)
    except pki.ErrorPki as e:
        raise ErrorExpediente(e.mensaje, e.estado) from e
    return {"motivo_revocacion": motivo, "serie": cert.serie}


def _revisar_validacion(datos: dict, exp: Expediente) -> dict:
    """Lo que el verificador declara haber revisado en persona. NUNCA se guarda la imagen ni el número completo de la
    identificación (minimización): con emisión presencial, solo la evidencia mínima para reconocerla después.

    - `ultimos_digitos`: los 4 últimos del folio/CIC, para distinguir esa credencial de otra de la misma persona.
    - `vigencia`: año hasta el que es válida.
    - `huella_escaneo` (opcional): SHA-256 del escaneo calculado EN EL NAVEGADOR; el escaneo no se sube. Permite
      demostrar después que un escaneo que alguien presente es el mismo que se revisó.
    """
    import re

    from django.conf import settings
    from django.utils import timezone

    identificacion = str(datos.get("identificacion", "")).upper()
    if identificacion not in IDENTIFICACIONES:
        raise ErrorExpediente(f"Identificación no admitida. Opciones: {', '.join(sorted(IDENTIFICACIONES))}", 400)
    faltan = [c for c in ("vigente", "coincide_foto", "coincide_datos") if datos.get(c) is not True]
    if faltan:
        raise ErrorExpediente("Para validar, la identificación debe estar vigente y coincidir la foto y los datos. "
                              "Si algo no coincide, pide corrección o rechaza", 400)
    revisado = {"identificacion": identificacion, "vigente": True, "coincide_foto": True, "coincide_datos": True,
                "metodo": "PRESENCIAL"}
    if not settings.LLAVE["EMISION_PRESENCIAL"]:
        return revisado

    from apps.biometria.servicio import enrolados, puede_autorizar

    ultimos = str(datos.get("ultimos_digitos", "")).strip().upper()
    if not re.fullmatch(r"[0-9A-Z]{4}", ultimos):
        raise ErrorExpediente("Escribe los 4 últimos caracteres del folio de la identificación", 400)
    try:
        vigencia = int(datos.get("vigencia"))
    except (TypeError, ValueError):
        vigencia = 0
    if not timezone.now().year <= vigencia <= timezone.now().year + 15:
        raise ErrorExpediente("Escribe el año de vigencia de la identificación (no puede estar vencida)", 400)
    huella = str(datos.get("huella_escaneo") or "").strip().lower()
    if huella and not re.fullmatch(r"[0-9a-f]{64}", huella):
        raise ErrorExpediente("La huella del escaneo debe ser un SHA-256 en hexadecimal", 400)
    if not puede_autorizar(exp.titular):
        raise ErrorExpediente("Antes de validar, enrola al menos una huella o un iris del titular", 400)
    revisado.update({"ultimos_digitos": ultimos, "vigencia": vigencia, "huella_escaneo": huella or None,
                     "biometria": sorted(f"{e.modalidad}:{e.posicion}" for e in enrolados(exp.titular))})
    return revisado


def _liberar_identificadores(u: Usuario, actor: Usuario, request) -> dict:
    """Suplantación: la cuenta se desactiva y el número de empleado y la CURP quedan libres para la persona real.
    Los valores originales quedan en el evento y en la bitácora."""
    original = {"numero_original": u.username, "curp_original": u.curp}
    u.username = f"{u.username}~{secrets.token_hex(4)}"[:150]
    u.curp = None
    u.is_active = False
    u.save(update_fields=["username", "curp", "is_active"])
    registrar("usuario.suplantacion", actor=f"usuario:{actor.username}", objeto=u, request=request, datos=original)
    from apps.biometria.servicio import desactivar

    original["biometria_desactivada"] = desactivar(u, "suplantacion", f"usuario:{actor.username}", request)
    return original


# ============================================================================================ emisión

def solicitar_certificado(u: Usuario, csr_pem: str, contrasena: str, request=None):
    """El titular manda la CSR que generó SU navegador (la llave privada nunca llega aquí).

    Exige volver a escribir la contraseña de la cuenta: una sesión olvidada abierta no basta para que otro pida un
    certificado a nombre del titular. Los fallos cuentan para el bloqueo de la cuenta.

    La contraseña se revisa FUERA de la transacción de emisión: si fallara dentro, el rollback borraría el contador
    de intentos y la bitácora, y el bloqueo nunca llegaría.
    """
    from django.conf import settings

    if settings.LLAVE["EMISION_PRESENCIAL"]:
        # Antes de revisar la contraseña: no es un intento fallido, es que aquí ya no se emite
        raise ErrorExpediente("Tu firma se genera en la ventanilla de LLAVE METRO: acude con tu identificación y "
                              "una memoria USB", 409)
    reautenticar(u, contrasena, "certificado.solicitud_rechazada", request)
    return _emitir_para_expediente(u, csr_pem, request)


def reautenticar(u: Usuario, contrasena: str, accion_fallo: str, request=None):
    """Vuelve a pedir la contraseña de la cuenta para una operación sensible. Va FUERA de cualquier transacción:
    dentro, el rollback borraría el contador de intentos y la bitácora, y el bloqueo nunca llegaría."""
    from apps.cuentas.servicios import bloqueada, registrar_fallo

    if bloqueada(u):
        raise ErrorExpediente("Demasiados intentos fallidos: espera 15 minutos", 401)
    if not u.check_password(contrasena or ""):
        registrar_fallo(u, request)
        registrar(accion_fallo, objeto=u, request=request, datos={"paso": "contrasena"})
        raise ErrorExpediente("La contraseña de tu cuenta no es correcta", 401)


@transaction.atomic
def _emitir_para_expediente(u: Usuario, csr_pem: str, request=None):
    from apps.pki import servicio as pki

    exp = Expediente.objects.select_for_update().filter(titular=u, estado=E.APROBADO).first()
    if exp is None:
        raise ErrorExpediente("Tu trámite debe estar APROBADO para obtener tu certificado")
    try:
        cert = pki.emitir(csr_pem, u, actor=f"usuario:{u.username}", expediente=exp, request=request)
    except pki.ErrorPki as e:
        raise ErrorExpediente(e.mensaje, e.estado) from e
    transicionar(exp, "emitir", None, datos={"serie": cert.serie, "huella": cert.huella_sha256}, request=request)
    return cert


@transaction.atomic
def emitir_en_ventanilla(exp: Expediente, oficial: Usuario, csr_pem: str, comprobacion_id, request=None):
    """La CSR la generó el navegador de la ventanilla, con la contraseña que tecleó el TITULAR (nunca llega aquí).
    Solo se emite si hay una comparación biométrica que COINCIDE, vigente, sin usar y hecha por este oficial. Todo
    en una transacción: si la AC falla, la comparación vuelve a quedar libre y el expediente sigue APROBADO."""
    from apps.biometria import servicio as biometria
    from apps.pki import servicio as pki

    exp = Expediente.objects.select_for_update().select_related("titular").get(pk=exp.pk)
    error = biometria.puede_emitir(exp, oficial)
    if error:
        raise error
    comp = biometria.consumir(comprobacion_id, exp, oficial)
    try:
        cert = pki.emitir(csr_pem, exp.titular, actor=f"usuario:{oficial.username}", expediente=exp,
                          request=request)
    except pki.ErrorPki as e:
        raise ErrorExpediente(e.mensaje, e.estado) from e
    transicionar(exp, "emitir", None, request=request, datos={
        "serie": cert.serie, "huella": cert.huella_sha256, "ventanilla": {
            "oficial": oficial.username, "comprobacion": str(comp.id), "modalidad": comp.modalidad,
            "puntaje": comp.puntaje, "proveedor": comp.proveedor}})
    return cert


# ============================================================================================ revocar y renovar

def revocar_por_titular(u: Usuario, cert, motivo_revocacion: str, detalle: str, contrasena: str, request=None):
    """"Perdí mi USB": el titular revoca SU certificado, de inmediato y para siempre. Lo ya firmado sigue válido."""
    from apps.pki import servicio as pki

    if cert.titular_id != u.pk:
        raise ErrorExpediente("No existe ese certificado", 404)
    if motivo_revocacion not in MOTIVOS_TITULAR:
        raise ErrorExpediente(f"Motivos que puedes elegir: {', '.join(MOTIVOS_TITULAR)}", 400)
    reautenticar(u, contrasena, "certificado.revocacion_rechazada", request)
    texto = (detalle or "").strip() or MOTIVOS_TITULAR[motivo_revocacion]
    with transaction.atomic():
        exp = cert.expediente
        if exp is not None and exp.estado == E.CERTIFICADO_EMITIDO:
            transicionar(exp, "revocar", u, motivo=texto, datos={"motivo_revocacion": motivo_revocacion},
                         request=request)
        else:  # emitido sin expediente (laboratorio) o expediente ya cerrado
            try:
                pki.revocar(cert, motivo_revocacion, actor=f"usuario:{u.username}", request=request)
            except pki.ErrorPki as e:
                raise ErrorExpediente(e.mensaje, e.estado) from e
    cert.refresh_from_db()
    return cert


ETIQUETA_RETO = b"LLAVE-METRO|renovacion|v1|"
SESION_RETO = "reto_renovacion"
VIDA_RETO = 300


def certificado_vigente(u: Usuario):
    from django.utils import timezone

    from apps.pki.models import Certificado

    return (Certificado.objects.filter(titular=u, estado=Certificado.Estado.VIGENTE,
                                       vigente_hasta__gt=timezone.now()).order_by("-vigente_hasta").first())


def puede_renovar(cert) -> bool:
    from django.conf import settings
    from django.utils import timezone

    if cert is None or cert.estado != "VIGENTE" or cert.vigente_hasta <= timezone.now():
        return False
    return (cert.vigente_hasta - timezone.now()).days <= settings.LLAVE["RENOVACION_DIAS"]


def reto_renovacion(u: Usuario, request) -> dict:
    """Un reto al azar que el titular firma con su llave ACTUAL: así demuestra que la sigue teniendo."""
    import base64
    import secrets
    import time

    cert = certificado_vigente(u)
    if not puede_renovar(cert):
        raise ErrorExpediente("Solo se renueva un certificado vigente en sus últimos días. Si venció o lo "
                              "revocaste, inicia un trámite nuevo")
    reto = secrets.token_bytes(32)
    request.session[SESION_RETO] = {"r": base64.b64encode(reto).decode(), "serie": cert.serie, "t": time.time()}
    return {"reto": base64.b64encode(reto).decode(), "etiqueta": ETIQUETA_RETO.decode(), "serie": cert.serie}


def _verificar_reto(cert, reto: bytes, firma: bytes) -> bool:
    from cryptography import x509 as cx509
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

    publica = cx509.load_der_x509_certificate(bytes(cert.der)).public_key()
    datos = ETIQUETA_RETO + reto
    try:
        if isinstance(publica, rsa.RSAPublicKey):
            publica.verify(firma, datos, padding.PKCS1v15(), hashes.SHA256())
        elif isinstance(publica, ec.EllipticCurvePublicKey):
            publica.verify(firma, datos, ec.ECDSA(hashes.SHA256()))
        else:
            return False
        return True
    except InvalidSignature:
        return False


def renovar(u: Usuario, firma_reto_b64: str, csr_pem: str, request):
    """Renovación estilo SAT: con la llave vigente se pide un certificado para una llave NUEVA. El anterior se revoca
    como "reemplazado" y todo pasa en una sola transacción: si falla la emisión, el anterior sigue vigente."""
    import base64
    import binascii
    import time

    from apps.pki import servicio as pki

    guardado = request.session.pop(SESION_RETO, None)  # un solo uso, salga bien o mal
    if not guardado or time.time() - guardado.get("t", 0) > VIDA_RETO:
        raise ErrorExpediente("El reto venció: vuelve a empezar la renovación", 400)
    cert = certificado_vigente(u)
    if cert is None or cert.serie != guardado["serie"] or not puede_renovar(cert):
        raise ErrorExpediente("Tu certificado ya no se puede renovar", 409)
    try:
        firma = base64.b64decode(firma_reto_b64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ErrorExpediente("La firma del reto no es válida", 400) from e
    if not _verificar_reto(cert, base64.b64decode(guardado["r"]), firma):
        registrar("certificado.renovacion_rechazada", objeto=u, request=request, datos={"paso": "posesion"})
        raise ErrorExpediente("La firma no corresponde a tu llave actual: elige el .key de tu certificado vigente",
                              403)
    with transaction.atomic():
        anterior = cert.expediente
        if anterior is not None and anterior.estado == E.CERTIFICADO_EMITIDO:
            transicionar(anterior, "revocar", None, motivo="Renovado: reemplazado por un certificado nuevo",
                         datos={"motivo_revocacion": "reemplazado"}, request=request)
        else:
            pki.revocar(cert, "reemplazado", actor="sistema", request=request)
        nuevo_exp = abrir(u, request)
        try:
            nuevo = pki.emitir(csr_pem, u, actor=f"usuario:{u.username}", expediente=nuevo_exp, request=request)
        except pki.ErrorPki as e:
            raise ErrorExpediente(e.mensaje, e.estado) from e
        transicionar(nuevo_exp, "renovar", None, datos={"serie": nuevo.serie, "renueva": cert.serie},
                     request=request)
    return nuevo


# ============================================================================================ titular

def abierto_de(u: Usuario) -> Expediente | None:
    return Expediente.objects.filter(titular=u).exclude(estado__in=FINALES).first()


@transaction.atomic
def abrir(u: Usuario, request=None) -> Expediente:
    """Abre el trámite. Se llama al registrarse; el personal (o quien fue rechazado) lo abre desde su inicio."""
    if abierto_de(u):
        raise ErrorExpediente("Ya tienes un trámite abierto")
    try:
        with transaction.atomic():
            exp = Expediente.objects.create(titular=u)
    except IntegrityError as e:  # dos peticiones a la vez: la restricción de la base decide
        raise ErrorExpediente("Ya tienes un trámite abierto") from e
    u.groups.add(*Group.objects.filter(name=TITULAR))
    EventoExpediente.objects.create(expediente=exp, accion="abrir", de="", a=exp.estado, actor=u, ip=ip_de(request))
    registrar("expediente.abrir", actor=f"usuario:{u.username}", objeto=exp, request=request)
    return exp


CAMPOS_EDITABLES = ("first_name", "apellido_paterno", "apellido_materno", "curp", "email", "telefono")


def datos_editables(u: Usuario) -> bool:
    exp = abierto_de(u)
    return exp is None or exp.estado in EDITABLES


@transaction.atomic
def actualizar_datos(u: Usuario, cambios: dict, request=None) -> Usuario:
    if not datos_editables(u):
        raise ErrorExpediente("Tus datos ya están en revisión o aprobados: si hay un error, pide al verificador que "
                              "te solicite una corrección")
    cambios = {k: v for k, v in cambios.items() if k in CAMPOS_EDITABLES}
    if "curp" in cambios and Usuario.objects.filter(curp=cambios["curp"]).exclude(pk=u.pk).exists():
        raise ErrorExpediente("Esa CURP ya tiene cuenta. Si no la creaste tú, acude con el verificador")
    antes = {k: getattr(u, k) for k in cambios}
    for k, v in cambios.items():
        setattr(u, k, v)
    u.save(update_fields=list(cambios) or None)
    distintos = [k for k in cambios if antes[k] != cambios[k]]
    if distintos:
        registrar("usuario.datos", objeto=u, request=request, datos={"campos": distintos})
    return u
