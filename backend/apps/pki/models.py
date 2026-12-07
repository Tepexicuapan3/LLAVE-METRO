import uuid

from django.conf import settings
from django.db import models


class Certificado(models.Model):
    """Registro de lo que emitió la AC. De aquí salen el OCSP y la CRL: es la fuente de verdad de la revocación."""

    class Estado(models.TextChoices):
        VIGENTE = "VIGENTE", "Vigente"
        REVOCADO = "REVOCADO", "Revocado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    serie = models.CharField(max_length=40, unique=True)  # hexadecimal, en minúsculas
    titular = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                related_name="certificados")
    # Expediente APROBADO que autorizó la emisión (vacío solo en los emitidos por `emitir_laboratorio`)
    expediente = models.OneToOneField("expedientes.Expediente", null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="certificado")
    numero_empleado = models.CharField(max_length=20, db_index=True)
    sujeto = models.CharField(max_length=500)
    huella_sha256 = models.CharField(max_length=64, unique=True)  # del certificado (DER)
    huella_llave = models.CharField(max_length=64, db_index=True)  # de la llave pública: no se reusa una llave
    der = models.BinaryField()
    vigente_desde = models.DateTimeField()
    vigente_hasta = models.DateTimeField()
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.VIGENTE, db_index=True)
    motivo_revocacion = models.CharField(max_length=30, blank=True)
    fecha_revocacion = models.DateTimeField(null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]

    def __str__(self):
        return f"{self.serie} · {self.numero_empleado} · {self.estado}"
