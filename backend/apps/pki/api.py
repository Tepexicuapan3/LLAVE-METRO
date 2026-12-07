"""Certificados del titular: listar y descargar. Solo lo público: LLAVE METRO nunca tiene la llave privada."""

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.roles import APROBADOR, AUDITOR, tiene_rol
from apps.cuentas.permisos import SESION_MFA

from .models import Certificado


def resumen(c: Certificado) -> dict:
    from django.utils import timezone

    return {"id": str(c.id), "serie": c.serie, "sujeto": c.sujeto, "huella_sha256": c.huella_sha256,
            "vigente_desde": c.vigente_desde.isoformat(), "vigente_hasta": c.vigente_hasta.isoformat(),
            "estado": c.estado, "vencido": c.vigente_hasta < timezone.now(),
            "motivo_revocacion": c.motivo_revocacion or None,
            "fecha_revocacion": c.fecha_revocacion.isoformat() if c.fecha_revocacion else None}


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
