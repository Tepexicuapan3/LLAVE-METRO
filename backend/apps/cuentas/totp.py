"""Segundo factor TOTP (RFC 6238) con pyotp. Un código aceptado no vuelve a servir (mismo diseño que SIFE)."""

import time

import pyotp
from django.conf import settings

PASO = 30


def nuevo_secreto() -> str:
    return pyotp.random_base32()


def uri(usuario) -> str:
    return pyotp.TOTP(usuario.totp_secreto).provisioning_uri(name=usuario.username,
                                                             issuer_name=settings.LLAVE["TOTP_EMISOR"])


def verificar(usuario, codigo: str, ahora: float | None = None) -> bool:
    """Acepta el paso actual o uno adyacente (reloj desfasado), y solo si es posterior al último usado."""
    codigo = (codigo or "").strip()
    if not usuario.totp_secreto or len(codigo) != 6 or not codigo.isdigit():
        return False
    ahora = time.time() if ahora is None else ahora
    t = pyotp.TOTP(usuario.totp_secreto)
    for desfase in (0, -1, 1):
        momento = ahora + desfase * PASO
        if t.at(momento) == codigo:
            paso = int(momento // PASO)
            if usuario.totp_ultimo_paso is not None and paso <= usuario.totp_ultimo_paso:
                return False
            usuario.totp_ultimo_paso = paso
            usuario.save(update_fields=["totp_ultimo_paso"])
            return True
    return False
