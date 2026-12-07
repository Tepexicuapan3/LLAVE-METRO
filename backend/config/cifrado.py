"""Cifrado en reposo de los secretos que el servidor debe poder leer (hoy: el TOTP del personal).

LLAVE_LLAVES_CIFRADO: una o más llaves Fernet separadas por coma; la PRIMERA cifra y todas descifran. Para rotar: agregar
la nueva al principio, volver a guardar los secretos y quitar la vieja. Sin llaves (solo PRUEBAS) se guardan en claro.
Si se pierden las llaves, se pierden esos secretos: respaldarlas aparte de la base.

Generar una llave:  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

PREFIJO = "cifrado:"


def _fernet() -> MultiFernet | None:
    llaves = settings.LLAVE["LLAVES_CIFRADO"]
    return MultiFernet([Fernet(k) for k in llaves]) if llaves else None


def cifrar(valor: str) -> str:
    f = _fernet()
    return PREFIJO + f.encrypt(valor.encode()).decode() if f and valor else valor


def descifrar(valor: str) -> str:
    if not valor.startswith(PREFIJO):
        return valor
    f = _fernet()
    try:
        if f is None:
            raise InvalidToken
        return f.decrypt(valor[len(PREFIJO):].encode()).decode()
    except InvalidToken as e:
        raise ImproperlyConfigured("LLAVE_LLAVES_CIFRADO no tiene la llave con la que se cifró este secreto") from e


class CampoCifrado(models.TextField):
    """Texto cifrado en la base y en claro en Python. No sirve para buscar: cada cifrado es distinto."""

    def from_db_value(self, valor, expression, connection):
        return valor if valor is None else descifrar(valor)

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return value if value is None else cifrar(value)
