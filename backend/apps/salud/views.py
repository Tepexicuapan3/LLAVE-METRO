from django.conf import settings
from django.db import connection
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def salud(request):
    """Chequeo público para el monitoreo y el healthcheck del contenedor. No expone configuración ni secretos."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        base = "ok"
    except Exception:  # noqa: BLE001 - cualquier falla de la base es "error", sin detalles hacia afuera
        base = "error"
    estado = "ok" if base == "ok" else "degradado"
    return Response(
        {"estado": estado, "base": base, "entorno": settings.LLAVE["ENTORNO"], "version": settings.LLAVE["VERSION"]},
        status=200 if estado == "ok" else 503,
    )
