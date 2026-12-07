from django.apps import AppConfig
from django.db.models.signals import post_migrate


def crear_roles(sender, **kwargs):
    from django.contrib.auth.models import Group

    from .roles import ROLES

    for nombre in ROLES:
        Group.objects.get_or_create(name=nombre)


class CuentasConfig(AppConfig):
    name = "apps.cuentas"
    verbose_name = "Cuentas"

    def ready(self):
        post_migrate.connect(crear_roles, sender=self)
