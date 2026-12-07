import hashlib
import json

from django.db import models
from django.utils import timezone

GENESIS = "0" * 64


def canonico(valor) -> str:
    return json.dumps(valor, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


class Registro(models.Model):
    """Bitácora de SOLO INSERCIÓN encadenada con SHA-256 (mismo diseño que SIFE).

    Cada fila guarda el hash de la anterior (`hash_anterior`, único): una fila alterada, borrada o insertada en medio
    rompe la cadena y `servicio.verificar()` lo detecta. Que sea único impide bifurcarla si dos procesos escriben a la
    vez. El id es secuencial a propósito: el orden ES el dato.
    """

    momento = models.DateTimeField(default=timezone.now)
    actor = models.CharField(max_length=150)  # usuario:10002 · sistema · anonimo
    accion = models.CharField(max_length=60, db_index=True)
    objeto_tipo = models.CharField(max_length=60, blank=True)
    objeto_id = models.CharField(max_length=64, blank=True, db_index=True)
    datos = models.JSONField(default=dict)
    ip = models.GenericIPAddressField(null=True, blank=True)
    hash_anterior = models.CharField(max_length=64, unique=True)
    hash = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["id"]

    def contenido(self) -> dict:
        return {
            "momento": self.momento.isoformat(), "actor": self.actor, "accion": self.accion,
            "objeto_tipo": self.objeto_tipo, "objeto_id": self.objeto_id, "datos": self.datos,
            "ip": self.ip, "hash_anterior": self.hash_anterior,
        }

    def calcular_hash(self) -> str:
        return hashlib.sha256(canonico(self.contenido()).encode()).hexdigest()

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("La bitácora es de solo inserción")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("La bitácora es de solo inserción")

    def __str__(self):
        return f"#{self.pk} {self.accion} {self.actor}"
