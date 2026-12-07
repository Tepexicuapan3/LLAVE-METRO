"""Autoridad certificadora de LABORATORIO de LLAVE METRO, con `cryptography` (sin criptografía propia).

    LLAVE METRO AC RAIZ DE LABORATORIO      RSA 4096 · 20 años · FUERA DE LÍNEA: solo la usan los comandos
     └── LLAVE METRO AC EMISORA DE LAB...   RSA 3072 · 10 años · firma certificados de titulares y la CRL
          └── LLAVE METRO OCSP DE LAB...    RSA 3072 · 2 años  · firma las respuestas OCSP (id-pkix-ocsp-nocheck)

- La llave de la RAÍZ va cifrada con SU contraseña (distinta de la del servidor) y el servidor nunca la carga: solo se
  usa para crear la emisora y renovar la CRL de la raíz (`manage.py crear_ac`, `manage.py renovar_crl_raiz`).
- La URL pública queda GRABADA en los certificados (OCSP, CRL, emisor). Se guarda en la carpeta de la AC y no se puede
  cambiar: los certificados ya emitidos seguirían apuntando a la anterior.
- Los nombres dicen "LABORATORIO - SIN VALIDEZ": nunca la marca de una AC real.

Este módulo no toca la base de datos: el registro de lo emitido vive en `models.Certificado` (ver servicio.py).
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509 import ocsp
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID, ObjectIdentifier

ORGANIZACION = "STC Metro (LABORATORIO)"
RAIZ = "LLAVE METRO AC RAIZ DE LABORATORIO - SIN VALIDEZ"
EMISORA = "LLAVE METRO AC EMISORA DE LABORATORIO - SIN VALIDEZ"
OCSP = "LLAVE METRO OCSP DE LABORATORIO - SIN VALIDEZ"
# Arco 2.999 = "example" (ITU-T X.660): nunca colisiona con una política real. El OID del STC es la decisión I-4.
OID_POLITICA = "2.999.3.1"
LEYENDA = "Certificado de LABORATORIO de LLAVE METRO. Sin validez juridica."
# RFC 9336 id-kp-documentSigning
EKU_FIRMA_DOCUMENTOS = ObjectIdentifier("1.3.6.1.5.5.7.3.36")

DIAS_RAIZ, DIAS_EMISORA, DIAS_OCSP = 7300, 3650, 730
DIAS_TITULAR_MAX = 730
RSA_MINIMO_TITULAR = 2048
CURVAS_TITULAR = {"secp256r1", "secp384r1"}

ARCHIVOS = {
    "raiz_llave": "raiz.key.pem", "raiz_cert": "raiz.cer.pem", "raiz_crl": "raiz.crl",
    "emisora_llave": "emisora.key.pem", "emisora_cert": "emisora.cer.pem",
    "ocsp_llave": "ocsp.key.pem", "ocsp_cert": "ocsp.cer.pem", "url": "url_publica.txt",
}

# Motivos de revocación que acepta LLAVE METRO → código RFC 5280
MOTIVOS = {
    "perdida_medio": x509.ReasonFlags.key_compromise,      # memoria USB o equipo perdido
    "robo": x509.ReasonFlags.key_compromise,
    "compromiso_llave": x509.ReasonFlags.key_compromise,
    "solicitud_titular": x509.ReasonFlags.unspecified,
    "error_emision": x509.ReasonFlags.superseded,
    "reemplazado": x509.ReasonFlags.superseded,
    "cambio_adscripcion": x509.ReasonFlags.affiliation_changed,
    "baja": x509.ReasonFlags.cessation_of_operation,
}


class ErrorPki(Exception):
    def __init__(self, mensaje: str, estado: int = 400):
        super().__init__(mensaje)
        self.mensaje, self.estado = mensaje, estado


@dataclass(frozen=True)
class Sujeto:
    """Identidad del titular. La pone LLAVE METRO con los datos del expediente, NUNCA la CSR."""

    nombre: str
    curp: str
    numero_empleado: str
    correo: str = ""


@dataclass
class Par:
    llave: rsa.RSAPrivateKey
    cert: x509.Certificate


def ahora() -> datetime:
    return datetime.now(UTC)


def _nombre(cn: str, **extra: str) -> x509.Name:
    atributos = [x509.NameAttribute(NameOID.COUNTRY_NAME, "MX"),
                 x509.NameAttribute(NameOID.ORGANIZATION_NAME, ORGANIZACION)]
    if extra.get("curp"):
        atributos.append(x509.NameAttribute(NameOID.SERIAL_NUMBER, extra["curp"]))
    if extra.get("uid"):
        atributos.append(x509.NameAttribute(NameOID.USER_ID, extra["uid"]))
    atributos.append(x509.NameAttribute(NameOID.COMMON_NAME, cn))
    return x509.Name(atributos)


def _uri(url: str) -> x509.UniformResourceIdentifier:
    return x509.UniformResourceIdentifier(url)


def _crl_dp(url: str) -> x509.CRLDistributionPoints:
    return x509.CRLDistributionPoints([x509.DistributionPoint([_uri(url)], None, None, None)])


def _ku(**activos: bool) -> x509.KeyUsage:
    campos = ["digital_signature", "content_commitment", "key_encipherment", "data_encipherment",
              "key_agreement", "key_cert_sign", "crl_sign", "encipher_only", "decipher_only"]
    return x509.KeyUsage(**{c: activos.get(c, False) for c in campos})


def bits_llave_publica(cert: x509.Certificate) -> bytes:
    """El contenido del BIT STRING subjectPublicKey (lo que OCSP llama issuerKeyHash, RFC 6960 §4.1.1)."""
    publica = cert.public_key()
    if isinstance(publica, rsa.RSAPublicKey):
        return publica.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.PKCS1)
    return publica.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _firmar(sujeto: x509.Name, publica, emisor: Par | None, llave_emisor, dias: int,
            extensiones: list[tuple[x509.ExtensionType, bool]]) -> x509.Certificate:
    desde = ahora() - timedelta(minutes=5)  # tolera diferencias de reloj
    b = (x509.CertificateBuilder()
         .subject_name(sujeto)
         .issuer_name(emisor.cert.subject if emisor else sujeto)
         .public_key(publica)
         .serial_number(x509.random_serial_number())
         .not_valid_before(desde)
         .not_valid_after(desde + timedelta(days=dias))
         .add_extension(x509.SubjectKeyIdentifier.from_public_key(publica), False)
         .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(
             emisor.cert.public_key() if emisor else publica), False))
    for ext, critica in extensiones:
        b = b.add_extension(ext, critica)
    return b.sign(llave_emisor, hashes.SHA256())


def _escribir_llave(ruta: Path, llave, clave: bytes):
    ruta.write_bytes(llave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.BestAvailableEncryption(clave)))


def _leer_llave(ruta: Path, clave: bytes):
    try:
        return serialization.load_pem_private_key(ruta.read_bytes(), password=clave)
    except (ValueError, TypeError) as e:
        raise ErrorPki(f"No se pudo abrir {ruta.name}: contraseña incorrecta o archivo dañado", 500) from e


def _crl_raiz(raiz: Par) -> bytes:
    """La raíz solo certifica a la emisora: su CRL va vacía mientras no se revoque la emisora. Vale un año."""
    momento = ahora()
    return (x509.CertificateRevocationListBuilder()
            .issuer_name(raiz.cert.subject)
            .last_update(momento - timedelta(minutes=5))
            .next_update(momento + timedelta(days=365))
            .add_extension(x509.CRLNumber(int(momento.timestamp())), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(raiz.cert.public_key()), False)
            .sign(raiz.llave, hashes.SHA256())
            .public_bytes(serialization.Encoding.DER))


# ============================================================================================ ceremonia (terminal)

def crear_ac(carpeta: Path, url: str, clave: str, clave_raiz: str) -> None:
    """Crea la jerarquía completa. Se corre UNA vez, desde la terminal (manage.py crear_ac)."""
    carpeta = Path(carpeta)
    if (carpeta / ARCHIVOS["raiz_cert"]).exists():
        raise ErrorPki(f"Ya hay una AC en {carpeta}. No se sobrescribe: los certificados emitidos dependen de ella",
                       409)
    if not clave or not clave_raiz or clave == clave_raiz:
        raise ErrorPki("La contraseña de la raíz y la del servidor son obligatorias y deben ser distintas")
    carpeta.mkdir(parents=True, exist_ok=True)
    url = url.rstrip("/")

    llave_raiz = rsa.generate_private_key(public_exponent=65537, key_size=4096)
    raiz = Par(llave_raiz, _firmar(_nombre(RAIZ), llave_raiz.public_key(), None, llave_raiz, DIAS_RAIZ, [
        (x509.BasicConstraints(ca=True, path_length=1), True),
        (_ku(key_cert_sign=True, crl_sign=True), True),
    ]))

    llave_emisora = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    emisora = Par(llave_emisora, _firmar(_nombre(EMISORA), llave_emisora.public_key(), raiz, llave_raiz,
                                         DIAS_EMISORA, [
        (x509.BasicConstraints(ca=True, path_length=0), True),
        (_ku(key_cert_sign=True, crl_sign=True), True),
        (_crl_dp(f"{url}/pki/crl/raiz.crl"), False),
        (x509.AuthorityInformationAccess([x509.AccessDescription(
            x509.AuthorityInformationAccessOID.CA_ISSUERS, _uri(f"{url}/pki/raiz.cer"))]), False),
    ]))

    llave_ocsp = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    respondedor = Par(llave_ocsp, _firmar(_nombre(OCSP), llave_ocsp.public_key(), emisora, llave_emisora, DIAS_OCSP, [
        (x509.BasicConstraints(ca=False, path_length=None), True),
        (_ku(digital_signature=True), True),
        (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.OCSP_SIGNING]), True),
        (x509.OCSPNoCheck(), False),
    ]))

    _escribir_llave(carpeta / ARCHIVOS["raiz_llave"], raiz.llave, clave_raiz.encode())
    _escribir_llave(carpeta / ARCHIVOS["emisora_llave"], emisora.llave, clave.encode())
    _escribir_llave(carpeta / ARCHIVOS["ocsp_llave"], respondedor.llave, clave.encode())
    for nombre, par in (("raiz_cert", raiz), ("emisora_cert", emisora), ("ocsp_cert", respondedor)):
        (carpeta / ARCHIVOS[nombre]).write_bytes(par.cert.public_bytes(serialization.Encoding.PEM))
    (carpeta / ARCHIVOS["raiz_crl"]).write_bytes(_crl_raiz(raiz))
    (carpeta / ARCHIVOS["url"]).write_text(url, encoding="utf-8")


def renovar_crl_raiz(carpeta: Path, clave_raiz: str) -> datetime:
    """La CRL de la raíz vale un año: se renueva con la llave de la raíz, desde la terminal."""
    carpeta = Path(carpeta)
    raiz = Par(_leer_llave(carpeta / ARCHIVOS["raiz_llave"], clave_raiz.encode()),
               x509.load_pem_x509_certificate((carpeta / ARCHIVOS["raiz_cert"]).read_bytes()))
    der = _crl_raiz(raiz)
    (carpeta / ARCHIVOS["raiz_crl"]).write_bytes(der)
    return x509.load_der_x509_crl(der).next_update_utc


# ============================================================================================ servidor

class Autoridad:
    """Lo que usa el servidor: la emisora y el respondedor OCSP. NUNCA carga la llave de la raíz."""

    def __init__(self, carpeta: Path, clave: str):
        self.carpeta = Path(carpeta)
        if not (self.carpeta / ARCHIVOS["raiz_cert"]).exists():
            raise ErrorPki("La AC no está creada: corre `manage.py crear_ac`", 503)
        self.url = (self.carpeta / ARCHIVOS["url"]).read_text(encoding="utf-8").strip()
        self.raiz = x509.load_pem_x509_certificate((self.carpeta / ARCHIVOS["raiz_cert"]).read_bytes())
        self.emisora = Par(_leer_llave(self.carpeta / ARCHIVOS["emisora_llave"], clave.encode()),
                           x509.load_pem_x509_certificate((self.carpeta / ARCHIVOS["emisora_cert"]).read_bytes()))
        self.ocsp = Par(_leer_llave(self.carpeta / ARCHIVOS["ocsp_llave"], clave.encode()),
                        x509.load_pem_x509_certificate((self.carpeta / ARCHIVOS["ocsp_cert"]).read_bytes()))

    # ------------------------------------------------------------------ emisión

    @staticmethod
    def revisar_csr(csr_pem: str) -> x509.CertificateSigningRequest:
        """La CSR prueba que quien la manda tiene la llave privada. Solo se acepta llave fuerte."""
        try:
            csr = x509.load_pem_x509_csr(csr_pem.encode())
        except ValueError as e:
            raise ErrorPki("La solicitud (CSR) no es válida") from e
        if not csr.is_signature_valid:
            raise ErrorPki("La firma de la CSR no es válida: no prueba que tengas la llave privada")
        publica = csr.public_key()
        if isinstance(publica, rsa.RSAPublicKey):
            if publica.key_size < RSA_MINIMO_TITULAR:
                raise ErrorPki(f"La llave RSA debe ser de al menos {RSA_MINIMO_TITULAR} bits")
        elif isinstance(publica, ec.EllipticCurvePublicKey):
            if publica.curve.name not in CURVAS_TITULAR:
                raise ErrorPki("Curva no permitida: usa P-256 o P-384")
        else:
            raise ErrorPki("Tipo de llave no permitido: usa RSA o curva elíptica P-256/P-384")
        return csr

    def emitir(self, csr_pem: str, sujeto: Sujeto, dias: int = DIAS_TITULAR_MAX) -> x509.Certificate:
        if not 1 <= dias <= DIAS_TITULAR_MAX:
            raise ErrorPki(f"La vigencia debe ser de 1 a {DIAS_TITULAR_MAX} días")
        if not sujeto.nombre or not sujeto.curp or not sujeto.numero_empleado:
            raise ErrorPki("Faltan nombre, CURP o número de empleado del titular")
        publica = self.revisar_csr(csr_pem).public_key()
        extensiones: list[tuple[x509.ExtensionType, bool]] = [
            (x509.BasicConstraints(ca=False, path_length=None), True),
            (_ku(digital_signature=True, content_commitment=True), True),
            (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION, EKU_FIRMA_DOCUMENTOS]), False),
            (x509.CertificatePolicies([x509.PolicyInformation(
                x509.ObjectIdentifier(OID_POLITICA), [x509.UserNotice(None, LEYENDA)])]), False),
            (_crl_dp(f"{self.url}/pki/crl/emisora.crl"), False),
            (x509.AuthorityInformationAccess([
                x509.AccessDescription(x509.AuthorityInformationAccessOID.OCSP, _uri(f"{self.url}/pki/ocsp")),
                x509.AccessDescription(x509.AuthorityInformationAccessOID.CA_ISSUERS,
                                       _uri(f"{self.url}/pki/emisora.cer")),
            ]), False),
        ]
        if sujeto.correo:
            extensiones.append((x509.SubjectAlternativeName([x509.RFC822Name(sujeto.correo)]), False))
        nombre = unicodedata.normalize("NFC", sujeto.nombre.strip())[:64]
        return _firmar(_nombre(nombre, curp=sujeto.curp, uid=sujeto.numero_empleado), publica, self.emisora,
                       self.emisora.llave, dias, extensiones)

    # ------------------------------------------------------------------ revocación

    def crl_emisora(self, revocados: list[tuple[int, datetime, str]]) -> bytes:
        """`revocados`: (serie, fecha de revocación, motivo de MOTIVOS). Vale 24 h; se regenera en cada consulta."""
        momento = ahora()
        b = (x509.CertificateRevocationListBuilder()
             .issuer_name(self.emisora.cert.subject)
             .last_update(momento - timedelta(minutes=1))
             .next_update(momento + timedelta(hours=24))
             .add_extension(x509.CRLNumber(int(momento.timestamp() * 1000)), False)
             .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self.emisora.cert.public_key()),
                            False))
        for serie, fecha, motivo in revocados:
            b = b.add_revoked_certificate(
                x509.RevokedCertificateBuilder().serial_number(serie).revocation_date(fecha)
                .add_extension(x509.CRLReason(MOTIVOS[motivo]), False).build())
        return b.sign(self.emisora.llave, hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    def crl_raiz(self) -> bytes:
        return (self.carpeta / ARCHIVOS["raiz_crl"]).read_bytes()

    def responder_ocsp(self, peticion_der: bytes, buscar) -> bytes:
        """`buscar(serie) -> (certificado, revocado: bool, fecha, motivo) | None` (lo da servicio.py con la base)."""
        try:
            req = ocsp.load_der_ocsp_request(peticion_der)
        except ValueError:
            return ocsp.OCSPResponseBuilder.build_unsuccessful(
                ocsp.OCSPResponseStatus.MALFORMED_REQUEST).public_bytes(serialization.Encoding.DER)
        h = hashes.Hash(req.hash_algorithm)
        h.update(bits_llave_publica(self.emisora.cert))
        if h.finalize() != req.issuer_key_hash:
            return ocsp.OCSPResponseBuilder.build_unsuccessful(
                ocsp.OCSPResponseStatus.UNAUTHORIZED).public_bytes(serialization.Encoding.DER)

        momento = ahora()
        encontrado = buscar(req.serial_number)
        b = ocsp.OCSPResponseBuilder()
        if encontrado is None:
            b = b.add_response_by_hash(
                issuer_name_hash=req.issuer_name_hash, issuer_key_hash=req.issuer_key_hash,
                serial_number=req.serial_number, algorithm=req.hash_algorithm, cert_status=ocsp.OCSPCertStatus.UNKNOWN,
                this_update=momento, next_update=momento + timedelta(hours=1), revocation_time=None,
                revocation_reason=None)
        else:
            cert, revocado, fecha, motivo = encontrado
            b = b.add_response(
                cert=cert, issuer=self.emisora.cert, algorithm=req.hash_algorithm,
                cert_status=ocsp.OCSPCertStatus.REVOKED if revocado else ocsp.OCSPCertStatus.GOOD,
                this_update=momento - timedelta(minutes=1), next_update=momento + timedelta(hours=1),
                revocation_time=fecha if revocado else None,
                revocation_reason=MOTIVOS[motivo] if revocado else None)
        b = b.responder_id(ocsp.OCSPResponderEncoding.HASH, self.ocsp.cert).certificates([self.ocsp.cert])
        try:
            b = b.add_extension(req.extensions.get_extension_for_class(x509.OCSPNonce).value, False)
        except x509.ExtensionNotFound:
            pass
        return b.sign(self.ocsp.llave, hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    # ------------------------------------------------------------------ publicación

    def certificado(self, cual: str) -> x509.Certificate:
        cert = {"raiz": self.raiz, "emisora": self.emisora.cert, "ocsp": self.ocsp.cert}.get(cual)
        if cert is None:
            raise ErrorPki("Certificado desconocido", 404)
        return cert
