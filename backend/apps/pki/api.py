"""Certificados del titular: listar y descargar. Solo lo público: LLAVE METRO nunca tiene la llave privada."""

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from django.http import HttpResponse
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.roles import APROBADOR, AUDITOR, tiene_rol
from apps.cuentas.permisos import SESION_MFA

from .models import Certificado


def resumen(c: Certificado) -> dict:
    from django.utils import timezone

    from apps.expedientes.servicio import puede_renovar

    return {"id": str(c.id), "serie": c.serie, "sujeto": c.sujeto, "huella_sha256": c.huella_sha256,
            "vigente_desde": c.vigente_desde.isoformat(), "vigente_hasta": c.vigente_hasta.isoformat(),
            "estado": c.estado, "vencido": c.vigente_hasta < timezone.now(),
            "dias_restantes": (c.vigente_hasta - timezone.now()).days,
            "puede_renovar": puede_renovar(c),
            "motivo_revocacion": c.motivo_revocacion or None,
            "fecha_revocacion": c.fecha_revocacion.isoformat() if c.fecha_revocacion else None}


def _error(e) -> Response:
    return Response({"detail": str(e)}, status=e.codigo)


class RevocarSerializer(serializers.Serializer):
    motivo_revocacion = serializers.CharField(max_length=30)
    detalle = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    contrasena = serializers.CharField(max_length=128)


class RevocarView(APIView):
    """POST /api/certificados/{id}/revocar/ {motivo_revocacion, detalle, contrasena} — el titular, sobre el suyo.
    El aprobador revoca desde la bandeja de expedientes (accion "revocar")."""

    roles = "autenticado"

    def post(self, request, pk):
        from apps.expedientes.servicio import ErrorExpediente, revocar_por_titular

        c = Certificado.objects.filter(pk=pk, titular=request.user).first()
        if c is None:
            return Response({"detail": "No existe ese certificado"}, status=status.HTTP_404_NOT_FOUND)
        s = RevocarSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            c = revocar_por_titular(request.user, c, s.validated_data["motivo_revocacion"],
                                    s.validated_data["detalle"], s.validated_data["contrasena"], request)
        except ErrorExpediente as e:
            return _error(e)
        return Response(resumen(c))


class RetoRenovacionView(APIView):
    """POST /api/certificados/renovacion/reto/ → {reto, etiqueta, serie}: se firma con la llave ACTUAL."""

    roles = "autenticado"

    def post(self, request):
        from apps.expedientes.servicio import ErrorExpediente, reto_renovacion

        try:
            return Response(reto_renovacion(request.user, request))
        except ErrorExpediente as e:
            return _error(e)


class RenovarSerializer(serializers.Serializer):
    firma_reto = serializers.CharField(max_length=2000)
    csr = serializers.CharField(max_length=20000)


class RenovarView(APIView):
    """POST /api/certificados/renovacion/ {firma_reto, csr} → certificado nuevo (el anterior queda "reemplazado")."""

    roles = "autenticado"

    def post(self, request):
        from apps.expedientes.servicio import ErrorExpediente, renovar

        s = RenovarSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            nuevo = renovar(request.user, s.validated_data["firma_reto"], s.validated_data["csr"], request)
        except ErrorExpediente as e:
            return _error(e)
        return Response(resumen(nuevo), status=status.HTTP_201_CREATED)


class MisCertificadosView(APIView):
    roles = "autenticado"

    def get(self, request):
        return Response([resumen(c) for c in Certificado.objects.filter(titular=request.user)])


class DescargarView(APIView):
    """GET /api/certificados/{id}/descargar/?formato=der|pem → {numero}.cer. El dueño, o personal con TOTP."""

    roles = "autenticado"

    def get(self, request, pk):
        c = Certificado.objects.filter(pk=pk).first()
        propio = c is not None and c.titular_id == request.user.pk
        personal = tiene_rol(request.user, APROBADOR, AUDITOR) and request.session.get(SESION_MFA)
        if c is None or not (propio or personal):
            return Response({"detail": "No existe ese certificado"}, status=status.HTTP_404_NOT_FOUND)
        der = bytes(c.der)
        if request.query_params.get("formato") == "pem":
            cuerpo = x509.load_der_x509_certificate(der).public_bytes(serialization.Encoding.PEM)
            r = HttpResponse(cuerpo, content_type="application/x-pem-file")
            r["Content-Disposition"] = f'attachment; filename="{c.numero_empleado}.pem"'
            return r
        r = HttpResponse(der, content_type="application/pkix-cert")
        r["Content-Disposition"] = f'attachment; filename="{c.numero_empleado}.cer"'
        return r
