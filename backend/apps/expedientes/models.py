import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Estado(models.TextChoices):
    REGISTRADO = "REGISTRADO", "Registrado"
    EN_REVISION = "EN_REVISION", "En revisión"
    PENDIENTE_DE_CORRECCION = "PENDIENTE_DE_CORRECCION", "Pendiente de corrección"
    IDENTIDAD_VALIDADA = "IDENTIDAD_VALIDADA", "Identidad validada"
    APROBADO = "APROBADO", "Aprobado"
    RECHAZADO = "RECHAZADO", "Rechazado"
    CERTIFICADO_EMITIDO = "CERTIFICADO_EMITIDO", "Certificado emitido"
    CERTIFICADO_REVOCADO = "CERTIFICADO_REVOCADO", "Certificado revocado"


# Estados que cierran el expediente: el titular puede abrir uno nuevo
FINALES = frozenset({Estado.RECHAZADO, Estado.CERTIFICADO_REVOCADO})
# Estados en los que el titular todavía puede corregir sus datos (después van grabados en el certificado)
EDITABLES = frozenset({Estado.REGISTRADO, Estado.PENDIENTE_DE_CORRECCION})


class Expediente(models.Model):
    """Trámite de un titular para obtener su certificado. Solo cambia de estado con `servicio.transicionar`."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    titular = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="expedientes")
    estado = models.CharField(max_length=30, choices=Estado.choices, default=Estado.REGISTRADO, db_index=True)
    # Quién validó la identidad: el aprobador debe ser otra persona
    verificador = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="expedientes_verificados")
    aprobador = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                  related_name="expedientes_aprobados")
    motivo = models.TextField(blank=True)  # el último motivo de corrección o rechazo, para mostrárselo al titular
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-creado"]
        constraints = [
            # Un solo expediente abierto por titular
            # sorted: un set no tiene orden estable entre ejecuciones y makemigrations vería un cambio falso
            models.UniqueConstraint(fields=["titular"], condition=~Q(estado__in=sorted(e.value for e in FINALES)),
                                    name="un_expediente_abierto_por_titular"),
        ]

    def __str__(self):
        return f"{self.titular.username} · {self.estado}"


class EventoExpediente(models.Model):
    """Cada transición: de dónde a dónde, quién, por qué y con qué evidencia. Solo inserción."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    expediente = models.ForeignKey(Expediente, on_delete=models.PROTECT, related_name="eventos")
    accion = models.CharField(max_length=30)
    de = models.CharField(max_length=30, blank=True)
    a = models.CharField(max_length=30)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                              related_name="+")
    motivo = models.TextField(blank=True)
    datos = models.JSONField(default=dict)
    ip = models.GenericIPAddressField(null=True, blank=True)
    momento = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["momento"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Los eventos del expediente son de solo inserción")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Los eventos del expediente son de solo inserción")
