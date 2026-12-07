"""Lo que una AC publica para que CUALQUIERA (SIFE, OpenSSL, Adobe) valide sus certificados. Sin sesión ni CSRF:
son vistas de Django puras, no de DRF, porque hablan DER, no JSON."""

import base64
import binascii
import json
import urllib.parse

from cryptography.hazmat.primitives import serialization
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods

from . import servicio
from .autoridad import ErrorPki

MAX_OCSP = 64 * 1024


def _error(e: ErrorPki) -> HttpResponse:
    return HttpResponse(json.dumps({"detail": e.mensaje}), status=e.estado, content_type="application/json")


def _binario(datos: bytes, tipo: str, cache: int, nombre: str = "") -> HttpResponse:
    r = HttpResponse(datos, content_type=tipo)
    r["Cache-Control"] = f"public, max-age={cache}"
    if nombre:
        r["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return r


@require_GET
def certificado_ac(request, cual: str, formato: str):
    try:
        cert = servicio.ac().certificado(cual)
    except ErrorPki as e:
        return _error(e)
    if formato == "pem":
        return _binario(cert.public_bytes(serialization.Encoding.PEM), "application/x-pem-file", 3600)
    return _binario(cert.public_bytes(serialization.Encoding.DER), "application/pkix-cert", 3600,
                    f"llave-metro-{cual}.cer")


@require_GET
def crl(request, cual: str):
    try:
        return _binario(servicio.crl(cual), "application/pkix-crl", 300)
    except ErrorPki as e:
        return _error(e)


@csrf_exempt
@require_http_methods(["POST"])
def ocsp_post(request):
    largo = int(request.META.get("CONTENT_LENGTH") or 0)
    if largo > MAX_OCSP:
        return HttpResponse(status=413)
    try:
        return _binario(servicio.responder_ocsp(request.body), "application/ocsp-response", 0)
    except ErrorPki as e:
        return _error(e)


@require_GET
def ocsp_get(request, peticion: str):
    """RFC 6960 apéndice A.1: la petición DER en base64 dentro de la URL (cacheable)."""
    texto = urllib.parse.unquote(peticion)
    try:
        der = base64.b64decode(texto + "=" * (-len(texto) % 4))
    except (binascii.Error, ValueError):
        der = b""
    try:
        return _binario(servicio.responder_ocsp(der[:MAX_OCSP]), "application/ocsp-response", 300)
    except ErrorPki as e:
        return _error(e)
