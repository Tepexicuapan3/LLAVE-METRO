import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """Cuenta de LLAVE METRO. El identificador interno es un UUID: nunca la CURP, el correo ni el teléfono.

    Los roles, el número de empleado, la CURP y el TOTP del personal llegan en la fase 2.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
