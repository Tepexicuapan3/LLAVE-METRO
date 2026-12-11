"""Biometría del titular para la emisión PRESENCIAL (docs/PLAN-EMISION-BIOMETRICA.md).

La biometría NO es la llave: solo autoriza a generarla. Se guarda la PLANTILLA (cifrada en reposo), nunca la imagen.
Se enrola al validar la identidad (verificador, con la identificación en la mano) y se compara 1:1 en la ventanilla
(otra persona: el oficial de emisión). Enrolar y comparar en el mismo momento no probaría nada.
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from config.cifrado import CampoCifrado


class Modalidad(models.TextChoices):
    FINGERPRINT = "FINGERPRINT", "Huella"
    IRIS = "IRIS", "Iris"
    FACE = "FACE", "Rostro"


# Las que pueden autorizar la emisión. El rostro, sin prueba de vida, se engaña con una foto: solo apoyo.
AUTORIZAN = frozenset({Modalidad.FINGERPRINT, Modalidad.IRIS})

POSICIONES = {
    Modalidad.FINGERPRINT: ["PULGAR_DERECHO", "INDICE_DERECHO", "MEDIO_DERECHO", "PULGAR_IZQUIERDO",
                            "INDICE_IZQUIERDO", "MEDIO_IZQUIERDO"],
    Modalidad.IRIS: ["OJO_DERECHO", "OJO_IZQUIERDO"],
    Modalidad.FACE: ["FRONTAL"],
}


class Enrolamiento(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    titular = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="enrolamientos")
    modalidad = models.CharField(max_length=12, choices=Modalidad.choices)
    posicion = models.CharField(max_length=20)
    plantilla = CampoCifrado()  # solo la plantilla del comparador, cifrada con LLAVE_LLAVES_CIFRADO
    proveedor = models.CharField(max_length=40)  # solo se comparan plantillas del mismo proveedor
    calidad = models.FloatField(null=True, blank=True)
    verificador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    expediente = models.ForeignKey("expedientes.Expediente", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="enrolamientos")
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["modalidad", "posicion"]
        constraints = [
            models.UniqueConstraint(fields=["titular", "modalidad", "posicion"], condition=Q(activo=True),
                                    name="un_enrolamiento_activo_por_posicion"),
        ]

    def __str__(self):
        return f"{self.titular.username} · {self.modalidad} {self.posicion}"


class Comprobacion(models.Model):
    """Una comparación 1:1 en la ventanilla. Si COINCIDE, autoriza UNA emisión, por poco tiempo y a ese oficial."""

    class Resultado(models.TextChoices):
        COINCIDE = "COINCIDE", "Coincide"
        NO_COINCIDE = "NO_COINCIDE", "No coincide"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    expediente = models.ForeignKey("expedientes.Expediente", on_delete=models.PROTECT, related_name="comprobaciones")
    titular = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    oficial = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    modalidad = models.CharField(max_length=12, choices=Modalidad.choices)
    resultado = models.CharField(max_length=12, choices=Resultado.choices)
    puntaje = models.FloatField()
    proveedor = models.CharField(max_length=40)
    creado = models.DateTimeField(auto_now_add=True)
    vence = models.DateTimeField()
    usada = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creado"]
