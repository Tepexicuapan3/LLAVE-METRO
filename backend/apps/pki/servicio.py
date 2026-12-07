"""La AC con la base de datos: emitir y revocar registran en `Certificado`, y de ahí salen OCSP y CRL."""

import hashlib
import threading
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.auditoria.servicio import registrar

from .autoridad import MOTIVOS, Autoridad, ErrorPki, Sujeto  # noqa: F401  (ErrorPki se reexporta)
from .models import Certificado

_candado = threading.Lock()
_ac: Autoridad | None = None


def carpeta() -> Path:
    c = Path(settings.LLAVE["AC_DATOS"]).resolve()
    repo = settings.BASE_DIR.parent.resolve()
    if c == repo or repo in c.parents:
        raise ErrorPki("Los datos de la AC no pueden estar dentro del repositorio de código", 500)
    return c


def ac() -> Autoridad:
    """Una sola instancia por proceso (abrir las llaves cuesta). `reiniciar()` la descarta (pruebas, renovación)."""
    global _ac
    with _candado:
        if _ac is None:
            _ac = Autoridad(carpeta(), settings.LLAVE["AC_CLAVE"])
            url = settings.LLAVE["URL_PUBLICA"].rstrip("/")
            if _ac.url != url:
                grabada, _ac = _ac.url, None
                raise ErrorPki(f"La AC nació con la URL {grabada} (grabada en sus certificados) y LLAVE_URL_PUBLICA "
                               f"dice {url}. Corrige LLAVE_URL_PUBLICA: la de la AC no se puede cambiar", 500)
        return _ac


def reiniciar():
    global _ac
    with _candado:
        _ac = None


def _sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _huella_llave(publica) -> str:
    return _sha256(publica.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo))


# ============================================================================================ emisión

@transaction.atomic
def emitir(csr_pem: str, titular, *, actor: str = "sistema", dias: int | None = None, expediente=None,
           request=None) -> Certificado:
    """Emite con la identidad del titular registrado. La llave pública de la CSR no puede estar en otro certificado
    vigente: una llave = un certificado (si se pierde la USB se revoca y se genera una llave NUEVA)."""
    autoridad = ac()
    csr = autoridad.revisar_csr(csr_pem)
    huella_llave = _huella_llave(csr.public_key())
    if Certificado.objects.filter(huella_llave=huella_llave).exists():
        raise ErrorPki("Esa llave ya se usó en otro certificado: genera una llave nueva", 409)
    if not titular.curp:
        raise ErrorPki("El titular no tiene CURP registrada", 400)
    sujeto = Sujeto(nombre=titular.nombre_completo(), curp=titular.curp, numero_empleado=titular.username,
                    correo=titular.email)
    cert = autoridad.emitir(csr_pem, sujeto, **({"dias": dias} if dias else {}))
    der = cert.public_bytes(serialization.Encoding.DER)
    registro = Certificado.objects.create(
        serie=format(cert.serial_number, "x"), titular=titular, expediente=expediente,
        numero_empleado=titular.username,
        sujeto=cert.subject.rfc4514_string(), huella_sha256=_sha256(der), huella_llave=huella_llave, der=der,
        vigente_desde=cert.not_valid_before_utc, vigente_hasta=cert.not_valid_after_utc)
    registrar("certificado.emitido", actor=actor, objeto=registro, request=request,
              datos={"serie": registro.serie, "titular": titular.username, "huella": registro.huella_sha256,
                     "vigente_hasta": registro.vigente_hasta.isoformat()})
    return registro


@transaction.atomic
def revocar(cert: Certificado, motivo: str, *, actor: str, request=None) -> Certificado:
    """Definitiva: un certificado revocado no vuelve a estar vigente."""
    if motivo not in MOTIVOS:
        raise ErrorPki(f"Motivo inválido. Opciones: {', '.join(sorted(MOTIVOS))}")
    cert = Certificado.objects.select_for_update().get(pk=cert.pk)
    if cert.estado == Certificado.Estado.REVOCADO:
        raise ErrorPki("El certificado ya está revocado: la revocación es definitiva", 409)
    cert.estado = Certificado.Estado.REVOCADO
    cert.motivo_revocacion = motivo
    cert.fecha_revocacion = timezone.now().replace(microsecond=0)  # OCSP y CRL trabajan en segundos
    cert.save(update_fields=["estado", "motivo_revocacion", "fecha_revocacion"])
    registrar("certificado.revocado", actor=actor, objeto=cert, request=request,
              datos={"serie": cert.serie, "motivo": motivo})
    return cert


# ============================================================================================ publicación

def _buscar(serie: int):
    cert = Certificado.objects.filter(serie=format(serie, "x")).first()
    if cert is None:
        return None
    revocado = cert.estado == Certificado.Estado.REVOCADO
    return (x509.load_der_x509_certificate(bytes(cert.der)), revocado, cert.fecha_revocacion,
            cert.motivo_revocacion or None)


def responder_ocsp(peticion_der: bytes) -> bytes:
    return ac().responder_ocsp(peticion_der, _buscar)


def crl(cual: str) -> bytes:
    if cual == "raiz":
        return ac().crl_raiz()
    if cual == "emisora":
        revocados = Certificado.objects.filter(estado=Certificado.Estado.REVOCADO).values_list(
            "serie", "fecha_revocacion", "motivo_revocacion")
        return ac().crl_emisora([(int(s, 16), f, m) for s, f, m in revocados])
    raise ErrorPki("CRL desconocida", 404)
