"""Comparadores biométricos detrás de una sola interfaz. Hoy: `simulado` (solo PRUEBAS).

Un driver real (huella SourceAFIS, iris) implementa lo mismo: `plantilla_de(muestra)` al enrolar y
`comparar(plantilla, muestra)` en la ventanilla, con su propio umbral. Cambiar de driver obliga a reenrolar: las
plantillas de un proveedor no se comparan con las de otro.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class MuestraInvalida(Exception):
    pass


@dataclass(frozen=True)
class Comparacion:
    puntaje: float
    coincide: bool


class Simulado:
    """La "huella" es un texto: coincide si es el mismo que se enroló (en la práctica, el número de empleado de
    quien pone el dedo). Sirve para probar el flujo completo y que una huella AJENA no autoriza."""

    proveedor = "simulado-v1"
    umbral = 60.0

    def _token(self, muestra: dict) -> str:
        if not isinstance(muestra, dict) or muestra.get("tipo") != "simulada":
            raise MuestraInvalida("El comparador simulado solo acepta muestras simuladas")
        token = str(muestra.get("token", "")).strip()
        if not token or len(token) > 64:
            raise MuestraInvalida("La muestra simulada está vacía o es demasiado larga")
        return token

    def plantilla_de(self, muestra: dict) -> tuple[str, float]:
        return hashlib.sha256(self._token(muestra).encode()).hexdigest(), 100.0

    def comparar(self, plantilla: str, muestra: dict) -> Comparacion:
        igual = hmac.compare_digest(plantilla, hashlib.sha256(self._token(muestra).encode()).hexdigest())
        puntaje = 100.0 if igual else 0.0
        return Comparacion(puntaje=puntaje, coincide=puntaje >= self.umbral)


DRIVERS = {"simulado": Simulado}


def comparador():
    nombre = settings.LLAVE["BIOMETRIA_DRIVER"]
    if nombre not in DRIVERS:
        raise ImproperlyConfigured(f"LLAVE_BIOMETRIA_DRIVER desconocido: {nombre}")
    if nombre == "simulado" and settings.LLAVE["ENTORNO"] != "PRUEBAS":
        raise ImproperlyConfigured("El comparador simulado solo existe en PRUEBAS")
    return DRIVERS[nombre]()
