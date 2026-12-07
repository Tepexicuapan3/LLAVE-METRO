"""registrar() y verificar() de la bitácora encadenada. Nunca se registran contraseñas, códigos TOTP ni secretos."""

import ipaddress
import json

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import GENESIS, Registro

REINTENTOS = 5


def actor_de(request) -> str:
    u = getattr(request, "user", None)
    if u is not None and u.is_authenticated:
        return f"usuario:{u.username}"
    return "anonimo"


def ip_de(request) -> str | None:
    if request is None:
        return None
    # Solo cuentan los saltos que agregaron NUESTROS proxies (los de la derecha); el resto lo escribe el cliente
    saltos = [x.strip() for x in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if x.strip()]
    ip = saltos[-min(settings.PROXIES, len(saltos))] if settings.PROXIES and saltos else request.META.get("REMOTE_ADDR")
    try:
        return str(ipaddress.ip_address(ip or ""))
    except ValueError:
        return None


def _normalizar(datos: dict | None) -> dict:
    # Lo que se hashea debe ser idéntico a lo que vuelve de la base: se fuerza a tipos JSON puros.
    return json.loads(json.dumps(datos or {}, default=str))


def registrar(accion: str, *, actor: str | None = None, objeto=None, objeto_tipo: str = "", objeto_id: str = "",
              datos: dict | None = None, request=None) -> Registro:
    if objeto is not None:
        objeto_tipo = objeto_tipo or objeto._meta.label_lower
        objeto_id = objeto_id or str(objeto.pk)
    actor = actor or (actor_de(request) if request is not None else "sistema")
    datos = _normalizar(datos)
    for intento in range(REINTENTOS):
        try:
            with transaction.atomic():
                ultimo = Registro.objects.select_for_update().order_by("-id").first()
                r = Registro(momento=timezone.now(), actor=actor[:150], accion=accion, objeto_tipo=objeto_tipo,
                             objeto_id=str(objeto_id)[:64], datos=datos, ip=ip_de(request),
                             hash_anterior=ultimo.hash if ultimo else GENESIS)
                r.hash = r.calcular_hash()
                r.save()
                return r
        except IntegrityError:
            # Otro proceso encadenó primero sobre el mismo `hash_anterior`: se reintenta sobre el nuevo último.
            if intento == REINTENTOS - 1:
                raise
    raise AssertionError("inalcanzable")


def verificar() -> dict:
    """Recorre toda la cadena. Devuelve ok, total y, si falla, el primer registro roto y por qué."""
    anterior = GENESIS
    total = 0
    for r in Registro.objects.order_by("id").iterator(chunk_size=2000):
        total += 1
        if r.hash_anterior != anterior:
            return {"ok": False, "total": total, "registro": r.pk,
                    "motivo": "La cadena está rota: falta o se insertó un registro antes de este"}
        if r.calcular_hash() != r.hash:
            return {"ok": False, "total": total, "registro": r.pk, "motivo": "El contenido del registro fue alterado"}
        anterior = r.hash
    return {"ok": True, "total": total, "ultimo_hash": anterior}
