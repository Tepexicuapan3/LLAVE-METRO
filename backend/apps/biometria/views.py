import base64

from django.db.models import Q
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.roles import APROBADOR, AUDITOR, OFICIAL_EMISION, VERIFICADOR
from apps.expedientes.models import Estado, Expediente
from apps.expedientes.servicio import ErrorExpediente, emitir_en_ventanilla
from apps.expedientes.views import serializar

from . import servicio
from .models import AUTORIZAN, POSICIONES, Modalidad


def _error(e: ErrorExpediente) -> Response:
    return Response({"detail": str(e)}, status=e.codigo)


def _expediente(pk) -> Expediente | None:
    return Expediente.objects.select_related("titular", "verificador", "aprobador").filter(pk=pk).first()


def _enrolamiento(e) -> dict:
    # Nunca la plantilla
    return {"id": str(e.id), "modalidad": e.modalidad, "posicion": e.posicion, "proveedor": e.proveedor,
            "calidad": e.calidad, "verificador": e.verificador.username, "creado": e.creado.isoformat()}


class CatalogoView(APIView):
    """GET /api/biometria/catalogo/ → modalidades, posiciones y cuáles autorizan la emisión."""

    roles = [VERIFICADOR, OFICIAL_EMISION]

    def get(self, request):
        from django.conf import settings

        return Response({"modalidades": dict(Modalidad.choices), "posiciones": POSICIONES,
                         "autorizan": sorted(AUTORIZAN), "driver": settings.LLAVE["BIOMETRIA_DRIVER"]})


class MuestraSerializer(serializers.Serializer):
    modalidad = serializers.CharField(max_length=12)
    posicion = serializers.CharField(max_length=20)
    muestra = serializers.DictField()


class EnrolamientosView(APIView):
    """GET: lo enrolado del titular (sin plantillas). POST {modalidad, posicion, muestra}: enrola (verificador)."""

    roles = [VERIFICADOR, APROBADOR, AUDITOR, OFICIAL_EMISION]

    def get(self, request, pk):
        exp = _expediente(pk)
        if exp is None:
            return Response({"detail": "No existe ese expediente"}, status=status.HTTP_404_NOT_FOUND)
        return Response({"consentimiento": servicio.dio_consentimiento(exp.titular),
                         "enrolados": [_enrolamiento(e) for e in servicio.enrolados(exp.titular)]})

    def post(self, request, pk):
        exp = _expediente(pk)
        if exp is None:
            return Response({"detail": "No existe ese expediente"}, status=status.HTTP_404_NOT_FOUND)
        s = MuestraSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            servicio.enrolar(exp, request.user, d["modalidad"], d["posicion"], d["muestra"], request)
        except ErrorExpediente as e:
            return _error(e)
        return Response({"consentimiento": True,
                         "enrolados": [_enrolamiento(e) for e in servicio.enrolados(exp.titular)]},
                        status=status.HTTP_201_CREATED)


# ============================================================================================ ventanilla

def _en_ventanilla(exp: Expediente, oficial) -> dict:
    error = servicio.puede_emitir(exp, oficial)
    return {**serializar(exp, oficial, detalle=False),
            "enrolados": [_enrolamiento(e) for e in servicio.enrolados(exp.titular)],
            "puede_emitir": error is None, "motivo": str(error) if error else ""}


class VentanillaView(APIView):
    """GET /api/ventanilla/?q= → expedientes APROBADOS listos para entregar la firma."""

    roles = [OFICIAL_EMISION]

    def get(self, request):
        qs = Expediente.objects.select_related("titular", "verificador", "aprobador").filter(
            estado=Estado.APROBADO).order_by("actualizado")
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(titular__username__icontains=q) | Q(titular__first_name__icontains=q)
                           | Q(titular__apellido_paterno__icontains=q) | Q(titular__curp__icontains=q))
        return Response([_en_ventanilla(e, request.user) for e in qs[:100]])


class CompararView(APIView):
    """POST /api/ventanilla/{id}/comparar/ {modalidad, posicion, muestra} → {id, resultado, puntaje, vence}."""

    roles = [OFICIAL_EMISION]

    def post(self, request, pk):
        exp = _expediente(pk)
        if exp is None:
            return Response({"detail": "No existe ese expediente"}, status=status.HTTP_404_NOT_FOUND)
        s = MuestraSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            c = servicio.comparar(exp, request.user, d["modalidad"], d["posicion"], d["muestra"], request)
        except ErrorExpediente as e:
            return _error(e)
        return Response({"id": str(c.id), "resultado": c.resultado, "puntaje": c.puntaje, "modalidad": c.modalidad,
                         "vence": c.vence.isoformat()})


class EmisionSerializer(serializers.Serializer):
    csr = serializers.CharField(max_length=20000)
    comprobacion = serializers.UUIDField()


class EmitirView(APIView):
    """POST /api/ventanilla/{id}/certificado/ {csr, comprobacion} → certificado + su .cer (DER en base64).

    El .cer va en la respuesta porque quien lo guarda en la USB es la ventanilla, no la sesión del titular.
    """

    roles = [OFICIAL_EMISION]

    def post(self, request, pk):
        from apps.pki.api import resumen

        exp = _expediente(pk)
        if exp is None:
            return Response({"detail": "No existe ese expediente"}, status=status.HTTP_404_NOT_FOUND)
        s = EmisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            cert = emitir_en_ventanilla(exp, request.user, s.validated_data["csr"], s.validated_data["comprobacion"],
                                        request)
        except ErrorExpediente as e:
            return _error(e)
        return Response({**resumen(cert), "numero_empleado": exp.titular.username,
                         "nombre_completo": exp.titular.nombre_completo(),
                         "cer_b64": base64.b64encode(bytes(cert.der)).decode()}, status=status.HTTP_201_CREATED)
