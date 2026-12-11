import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models

from config.cifrado import CampoCifrado


class Usuario(AbstractUser):
    """Cuenta de LLAVE METRO. El identificador interno es un UUID: nunca la CURP, el correo ni el teléfono.

    `username` = número de empleado del STC (el mismo con el que SIFE identifica al firmante).
    `first_name` = nombre(s); los apellidos van separados porque así se escriben en el certificado.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actualizado = models.DateTimeField(auto_now=True)
    apellido_paterno = models.CharField(max_length=100, blank=True)
    apellido_materno = models.CharField(max_length=100, blank=True)
    curp = models.CharField(max_length=18, unique=True, null=True, blank=True)
    telefono = models.CharField(max_length=15, blank=True)
    # Segundo factor del personal (RFC 6238), cifrado en reposo
    totp_secreto = CampoCifrado(blank=True)
    totp_confirmado = models.BooleanField(default=False)
    totp_ultimo_paso = models.BigIntegerField(null=True, blank=True)  # anti-reuso del mismo código
    # Bloqueo temporal por contraseñas o códigos equivocados (servicios.registrar_fallo)
    intentos_fallidos = models.PositiveSmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)
    # Contraseña restablecida por un ADMIN: es temporal, vence y hay que cambiarla antes de entrar
    debe_cambiar_contrasena = models.BooleanField(default=False)
    contrasena_temporal_vence = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    @property
    def numero_empleado(self) -> str:
        return self.username

    def nombre_completo(self) -> str:
        return " ".join(p for p in (self.first_name, self.apellido_paterno, self.apellido_materno) if p)


class Consentimiento(models.Model):
    """Aceptación de un documento (aviso de privacidad) en una versión concreta. Solo inserción."""

    class Documento(models.TextChoices):
        AVISO_PRIVACIDAD = "AVISO_PRIVACIDAD", "Aviso de privacidad"
        # Consentimiento EXPRESO para datos sensibles: lo da el titular desde su sesión, no el verificador
        BIOMETRIA = "BIOMETRIA", "Tratamiento de datos biométricos"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="consentimientos")
    documento = models.CharField(max_length=30, choices=Documento.choices)
    version = models.CharField(max_length=30)
    momento = models.DateTimeField(auto_now_add=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["usuario", "documento", "version"], name="consentimiento_unico")]
