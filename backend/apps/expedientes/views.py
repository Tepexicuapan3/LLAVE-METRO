from django.db.models import Q
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.roles import APROBADOR, AUDITOR, VERIFICADOR
from apps.cuentas.servicios import RE_CURP, RE_TELEFONO
from apps.cuentas.views import LoginThrottle

from . import servicio
from .models import Estado, Expediente
from .servicio import ErrorExpediente


def _error(e: ErrorExpediente) -> Response:
    return Response({"detail": str(e)}, status=e.codigo)


def _titular(u) -> dict:
    return {"numero_empleado": u.username, "nombre": u.first_name, "apellido_paterno": u.apellido_paterno,
            "apellido_materno": u.apellido_materno, "nombre_completo": u.nombre_completo(), "curp": u.curp,
            "correo": u.email, "telefono": u.telefono}


def _evento(ev) -> dict:
    return {"accion": ev.accion, "de": ev.de, "a": ev.a, "motivo": ev.motivo, "momento": ev.momento.isoformat(),
            "actor": ev.actor.username if ev.actor else "sistema", "datos": ev.datos}


def serializar(exp: Expediente, actor, detalle: bool = True) -> dict:
    datos = {"id": str(exp.id), "estado": exp.estado, "estado_texto": exp.get_estado_display(), "motivo": exp.motivo,
             "creado": exp.creado.isoformat(), "actualizado": exp.actualizado.isoformat(),
             "titular": _titular(exp.titular),
             "verificador": exp.verificador.username if exp.verificador else None,
             "aprobador": exp.aprobador.username if exp.aprobador else None,
             "acciones": servicio.acciones_disponibles(exp, actor)}
    if detalle:
        datos["eventos"] = [_evento(ev) for ev in exp.eventos.select_related("actor")]
    return datos


# ============================================================================================ titular

class MiExpedienteView(APIView):
    """GET: el trámite abierto (o null) y si puede editar sus datos. POST: abre uno nuevo."""

    roles = "autenticado"

    def get(self, request):
        exp = servicio.abierto_de(request.user)
        ultimo = exp or Expediente.objects.filter(titular=request.user).first()
        from django.conf import settings

        from apps.biometria.servicio import dio_consentimiento

        return Response({"expediente": serializar(ultimo, request.user) if ultimo else None,
                         "abierto": exp is not None, "datos_editables": servicio.datos_editables(request.user),
                         "emision_presencial": settings.LLAVE["EMISION_PRESENCIAL"],
                         "consentimiento_biometrico": dio_consentimiento(request.user)})

    def post(self, request):
        try:
            exp = servicio.abrir(request.user, request)
        except ErrorExpediente as e:
            return _error(e)
        return Response({"expediente": serializar(exp, request.user), "abierto": True, "datos_editables": True},
                        status=status.HTTP_201_CREATED)


class ConsentimientoBiometricoView(APIView):
    """POST /api/expedientes/mio/consentimiento-biometrico/ {acepto: true}: consentimiento expreso del titular."""

    roles = "autenticado"

    def post(self, request):
        from apps.biometria.servicio import consentir

        if request.data.get("acepto") is not True:
            return Response({"detail": "Marca que aceptas el tratamiento de tus datos biométricos"},
                            status=status.HTTP_400_BAD_REQUEST)
        consentir(request.user, request)
        return Response({"consentimiento_biometrico": True})


class EnviarView(APIView):
    """POST: el titular manda su trámite a revisión (también después de corregir)."""

    roles = "autenticado"

    def post(self, request):
        exp = servicio.abierto_de(request.user)
        if exp is None:
            return Response({"detail": "No tienes un trámite abierto"}, status=status.HTTP_404_NOT_FOUND)
        try:
            exp = servicio.transicionar(exp, "enviar", request.user, request=request)
        except ErrorExpediente as e:
            return _error(e)
        return Response({"expediente": serializar(exp, request.user)})


class DatosSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=100, required=False)
    apellido_paterno = serializers.CharField(max_length=100, required=False)
    apellido_materno = serializers.CharField(max_length=100, required=False, allow_blank=True)
    curp = serializers.CharField(max_length=18, required=False)
    correo = serializers.EmailField(required=False)
    telefono = serializers.CharField(max_length=16, required=False, allow_blank=True)

    def validate_curp(self, v):
        v = v.strip().upper()
        if not RE_CURP.match(v):
            raise serializers.ValidationError("La CURP no tiene un formato válido")
        return v

    def validate_telefono(self, v):
        v = v.replace(" ", "")
        if v and not RE_TELEFONO.match(v):
            raise serializers.ValidationError("Teléfono de 10 a 15 dígitos")
        return v


class MisDatosView(APIView):
    """PUT: corrige los datos personales, solo mientras el trámite está REGISTRADO o PENDIENTE_DE_CORRECCION."""

    roles = "autenticado"

    def put(self, request):
        s = DatosSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        nombres = {"nombre": "first_name", "correo": "email"}
        cambios = {nombres.get(k, k): (v.strip() if isinstance(v, str) else v) for k, v in s.validated_data.items()}
        try:
            u = servicio.actualizar_datos(request.user, cambios, request)
        except ErrorExpediente as e:
            return _error(e)
        return Response(_titular(u))


class SolicitudSerializer(serializers.Serializer):
    csr = serializers.CharField(max_length=20000)
    contrasena = serializers.CharField(max_length=128)


class MiCertificadoView(APIView):
    """POST /api/expedientes/mio/certificado/ {csr, contrasena} → certificado emitido.

    `contrasena` es la de la CUENTA (reautenticación), nunca la de la llave: esa no sale del navegador.
    """

    roles = "autenticado"
    throttle_classes = [LoginThrottle]

    def post(self, request):
        from apps.pki.api import resumen

        s = SolicitudSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            cert = servicio.solicitar_certificado(request.user, s.validated_data["csr"],
                                                  s.validated_data["contrasena"], request)
        except ErrorExpediente as e:
            return _error(e)
        return Response(resumen(cert), status=status.HTTP_201_CREATED)


# ============================================================================================ personal

class ListaView(APIView):
    """GET /api/expedientes/?estado=EN_REVISION&q= → bandeja del personal (máx. 100, los más antiguos primero)."""

    roles = [VERIFICADOR, APROBADOR, AUDITOR]

    def get(self, request):
        qs = Expediente.objects.select_related("titular", "verificador", "aprobador").order_by("actualizado")
        estado = request.query_params.get("estado")
        if estado:
            if estado not in Estado.values:
                return Response({"detail": "Estado desconocido"}, status=status.HTTP_400_BAD_REQUEST)
            qs = qs.filter(estado=estado)
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(titular__username__icontains=q) | Q(titular__first_name__icontains=q)
                           | Q(titular__apellido_paterno__icontains=q) | Q(titular__curp__icontains=q))
        return Response({"estados": dict(Estado.choices),
                         "expedientes": [serializar(e, request.user, detalle=False) for e in qs[:100]]})


class DetalleView(APIView):
    roles = [VERIFICADOR, APROBADOR, AUDITOR]

    def get(self, request, pk):
        exp = Expediente.objects.select_related("titular").filter(pk=pk).first()
        if exp is None:
            return Response({"detail": "No existe ese expediente"}, status=status.HTTP_404_NOT_FOUND)
        return Response(serializar(exp, request.user))


class TransicionSerializer(serializers.Serializer):
    # "emitir" y "enviar" no se piden por aquí: los dispara la emisión (fase 6) y el titular
    accion = serializers.ChoiceField(choices=["validar_identidad", "pedir_correccion", "rechazar", "aprobar",
                                              "revocar"])
    motivo = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    datos = serializers.DictField(required=False, default=dict)


class TransicionView(APIView):
    """POST /api/expedientes/{id}/transicion/ {accion, motivo, datos} — el servidor decide si procede."""

    roles = [VERIFICADOR, APROBADOR]

    def post(self, request, pk):
        exp = Expediente.objects.filter(pk=pk).first()
        if exp is None:
            return Response({"detail": "No existe ese expediente"}, status=status.HTTP_404_NOT_FOUND)
        s = TransicionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            exp = servicio.transicionar(exp, s.validated_data["accion"], request.user,
                                        motivo=s.validated_data["motivo"], datos=s.validated_data["datos"],
                                        request=request)
        except ErrorExpediente as e:
            return _error(e)
        return Response(serializar(exp, request.user))
