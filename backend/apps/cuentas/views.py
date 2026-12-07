"""Acceso con sesión de Django (cookie HttpOnly + CSRF).

- Titular: contraseña → sesión.
- Personal (cualquier rol además de TITULAR): contraseña → "pendiente de TOTP" en la sesión (5 min) → código TOTP →
  sesión con `mfa`. La primera vez, el pendiente solo sirve para dar de alta el TOTP.

Las vistas sin sesión llevan `csrf_protect`: DRF no exige CSRF a quien no ha iniciado sesión, y eso permitiría que otra
página deje a la víctima dentro de la cuenta del atacante (login CSRF).
"""

import time

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.auditoria.servicio import registrar

from . import totp
from .models import Usuario
from .permisos import SESION_MFA
from .roles import ADMIN, PERSONAL, ROLES, es_personal, roles_de
from .servicios import (RE_CURP, RE_NUMERO, RE_TELEFONO, ErrorCuenta, asignar_roles_personal, bloqueada,
                        cambiar_activo, desbloquear, registrar_acceso, registrar_fallo, registrar_titular,
                        restablecer_contrasena, restablecer_totp, temporal_vencida)

SESION_PENDIENTE = "pendiente_totp"
# El mismo texto si la cuenta no existe, si la contraseña está mal o si está bloqueada: no revela cuál
NO_ENTRA = {"detail": "Número de empleado o contraseña incorrectos. Tras 5 intentos fallidos la cuenta se bloquea "
                      "15 minutos"}
BLOQUEADA = {"detail": "Demasiados intentos fallidos: espera 15 minutos y vuelve a iniciar sesión"}
VENCIDO = {"detail": "Se venció el tiempo para el código: vuelve a iniciar sesión"}


class LoginThrottle(AnonRateThrottle):
    scope = "login"


class TotpThrottle(AnonRateThrottle):
    scope = "totp"


class RegistroThrottle(AnonRateThrottle):
    scope = "registro"


def perfil(u: Usuario, request) -> dict:
    return {
        "id": str(u.pk),
        "numero_empleado": u.username,
        "nombre": u.first_name,
        "apellido_paterno": u.apellido_paterno,
        "apellido_materno": u.apellido_materno,
        "nombre_completo": u.nombre_completo(),
        "curp": u.curp,
        "correo": u.email,
        "telefono": u.telefono,
        "roles": roles_de(u),
        "mfa": bool(request.session.get(SESION_MFA)),
    }


def _pendiente(request, cambio: bool = False) -> Usuario | None:
    """El usuario que ya dio su contraseña. `cambio=True` = el que debe cambiar su temporal; un pendiente de cambio
    NUNCA sirve para el TOTP (y al revés)."""
    datos = request.session.get(SESION_PENDIENTE) or {}
    if bool(datos.get("cambio")) != cambio:
        return None
    if time.time() - datos.get("t", 0) > settings.LLAVE["PENDIENTE_TOTP_SEGUNDOS"]:
        return None
    return Usuario.objects.filter(pk=datos.get("u"), is_active=True).first()


def _error(e: ErrorCuenta) -> Response:
    return Response({"detail": str(e)}, status=e.codigo)


# ============================================================================================ sin sesión

class AvisoPrivacidadView(APIView):
    """GET /api/cuentas/aviso/ → {version, texto} (público: se lee antes de registrarse)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        from pathlib import Path

        texto = (Path(__file__).with_name("aviso_privacidad.md")).read_text(encoding="utf-8")
        return Response({"version": settings.LLAVE["AVISO_VERSION"], "texto": texto})


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """GET /api/cuentas/csrf/ → pone la cookie `csrftoken` que el portal devuelve en X-CSRFToken."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"ok": True})


class RegistroSerializer(serializers.Serializer):
    numero_empleado = serializers.RegexField(RE_NUMERO, error_messages={"invalid": "Solo letras, números y guiones"})
    curp = serializers.CharField(max_length=18)
    nombre = serializers.CharField(max_length=100)
    apellido_paterno = serializers.CharField(max_length=100)
    apellido_materno = serializers.CharField(max_length=100, allow_blank=True, required=False, default="")
    correo = serializers.EmailField()
    telefono = serializers.CharField(max_length=16, allow_blank=True, required=False, default="")
    contrasena = serializers.CharField(max_length=128, write_only=True)
    acepto_aviso = serializers.BooleanField()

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

    def validate_acepto_aviso(self, v):
        if not v:
            raise serializers.ValidationError("Debes aceptar el aviso de privacidad para continuar")
        return v

    def validate(self, datos):
        candidato = Usuario(username=datos["numero_empleado"], first_name=datos["nombre"],
                            apellido_paterno=datos["apellido_paterno"], email=datos["correo"])
        try:
            validate_password(datos["contrasena"], candidato)
        except ValidationError as e:
            raise serializers.ValidationError({"contrasena": list(e.messages)}) from e
        return datos


@method_decorator(csrf_protect, name="dispatch")
class RegistroView(APIView):
    """POST /api/cuentas/registro/ → crea al TITULAR e inicia su sesión."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RegistroThrottle]

    def post(self, request):
        s = RegistroSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            u = registrar_titular(numero_empleado=d["numero_empleado"], curp=d["curp"], nombre=d["nombre"].strip(),
                                  apellido_paterno=d["apellido_paterno"].strip(),
                                  apellido_materno=d["apellido_materno"].strip(), correo=d["correo"],
                                  telefono=d["telefono"], contrasena=d["contrasena"], request=request)
        except ErrorCuenta as e:
            return _error(e)
        login(request, u, backend="django.contrib.auth.backends.ModelBackend")
        request.session[SESION_MFA] = False
        return Response({"perfil": perfil(u, request)}, status=status.HTTP_201_CREATED)


class LoginSerializer(serializers.Serializer):
    numero_empleado = serializers.CharField(max_length=150)
    contrasena = serializers.CharField(max_length=128)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    """POST /api/cuentas/login/ → {perfil} (titular) o {requiere_totp, requiere_alta_totp} (personal)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginThrottle]

    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        numero = s.validated_data["numero_empleado"]
        u = authenticate(request, username=numero, password=s.validated_data["contrasena"])
        cuenta = u or Usuario.objects.filter(username=numero, is_active=True).first()
        if u is None or bloqueada(u):
            registrar("acceso.fallido", actor="anonimo", objeto_tipo="cuentas.usuario", objeto_id=numero[:64],
                      request=request, datos={"paso": "bloqueada" if cuenta and bloqueada(cuenta) else "contrasena"})
            if cuenta and not bloqueada(cuenta):
                registrar_fallo(cuenta, request)
            return Response(NO_ENTRA, status=status.HTTP_401_UNAUTHORIZED)

        if request.user.is_authenticated:
            logout(request)
        request.session.cycle_key()  # contra fijación de sesión
        if u.debe_cambiar_contrasena:
            if temporal_vencida(u):
                registrar("acceso.fallido", actor=f"usuario:{u.username}", objeto=u, request=request,
                          datos={"paso": "contrasena_temporal_vencida"})
                return Response({"detail": "Tu contraseña temporal venció: pide al administrador que la restablezca"},
                                status=status.HTTP_401_UNAUTHORIZED)
            # Pendiente de cambio: no sirve ni para el TOTP ni para entrar hasta que elija la suya
            request.session[SESION_PENDIENTE] = {"u": str(u.pk), "t": time.time(), "cambio": True}
            return Response({"requiere_cambio_contrasena": True})
        return _seguir(u, request)


def _seguir(u: Usuario, request) -> Response:
    """Después de la contraseña (o de cambiar la temporal): el personal pasa al TOTP; el titular entra."""
    if es_personal(u):
        request.session[SESION_PENDIENTE] = {"u": str(u.pk), "t": time.time()}
        return Response({"requiere_totp": True, "requiere_alta_totp": not u.totp_confirmado})
    login(request, u, backend="django.contrib.auth.backends.ModelBackend")
    request.session[SESION_MFA] = False
    registrar_acceso(u)
    registrar("acceso.exitoso", actor=f"usuario:{u.username}", objeto=u, request=request)
    return Response({"perfil": perfil(u, request)})


class NuevaContrasenaSerializer(serializers.Serializer):
    nueva = serializers.CharField(max_length=128)


@method_decorator(csrf_protect, name="dispatch")
class CambiarTemporalView(APIView):
    """POST /api/cuentas/contrasena/temporal/ {nueva} → sigue como un login normal (TOTP o sesión)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginThrottle]

    def post(self, request):
        s = NuevaContrasenaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        u = _pendiente(request, cambio=True)
        if u is None:
            return Response(VENCIDO, status=status.HTTP_401_UNAUTHORIZED)
        if temporal_vencida(u):
            return Response({"detail": "Tu contraseña temporal venció: pide al administrador que la restablezca"},
                            status=status.HTTP_401_UNAUTHORIZED)
        nueva = s.validated_data["nueva"]
        if u.check_password(nueva):
            return Response({"detail": "La nueva contraseña debe ser distinta de la temporal"},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(nueva, u)
        except ValidationError as e:
            return Response({"detail": " ".join(e.messages)}, status=status.HTTP_400_BAD_REQUEST)
        u.set_password(nueva)
        u.debe_cambiar_contrasena = False
        u.contrasena_temporal_vence = None
        u.save(update_fields=["password", "debe_cambiar_contrasena", "contrasena_temporal_vence"])
        registrar("usuario.contrasena_cambiada", actor=f"usuario:{u.username}", objeto=u, request=request,
                  datos={"origen": "temporal"})
        return _seguir(u, request)


@method_decorator(csrf_protect, name="dispatch")
class AltaTotpView(APIView):
    """POST /api/cuentas/totp/alta/ → {secreto, uri}. Solo si todavía no tiene TOTP confirmado."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [TotpThrottle]

    def post(self, request):
        u = _pendiente(request)
        if u is None:
            return Response(VENCIDO, status=status.HTTP_401_UNAUTHORIZED)
        if u.totp_confirmado:
            return Response({"detail": "El segundo factor ya está configurado"}, status=status.HTTP_409_CONFLICT)
        u.totp_secreto = totp.nuevo_secreto()
        u.totp_ultimo_paso = None
        u.save(update_fields=["totp_secreto", "totp_ultimo_paso"])
        registrar("totp.alta_iniciada", actor=f"usuario:{u.username}", objeto=u, request=request)
        return Response({"secreto": u.totp_secreto, "uri": totp.uri(u)})


class CodigoSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=6, min_length=6)


@method_decorator(csrf_protect, name="dispatch")
class VerificarTotpView(APIView):
    """POST /api/cuentas/totp/verificar/ {codigo} → {perfil} con sesión `mfa`."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [TotpThrottle]

    def post(self, request):
        s = CodigoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        u = _pendiente(request)
        if u is None:
            return Response(VENCIDO, status=status.HTTP_401_UNAUTHORIZED)
        if bloqueada(u):
            return Response(BLOQUEADA, status=status.HTTP_401_UNAUTHORIZED)
        if not totp.verificar(u, s.validated_data["codigo"]):
            registrar_fallo(u, request)
            registrar("acceso.fallido", actor=f"usuario:{u.username}", objeto=u, datos={"paso": "totp"}, request=request)
            return Response({"detail": "Código incorrecto o ya utilizado"}, status=status.HTTP_401_UNAUTHORIZED)
        if not u.totp_confirmado:
            u.totp_confirmado = True
            u.save(update_fields=["totp_confirmado"])
            registrar("totp.alta_confirmada", actor=f"usuario:{u.username}", objeto=u, request=request)
        request.session.pop(SESION_PENDIENTE, None)
        login(request, u, backend="django.contrib.auth.backends.ModelBackend")
        request.session[SESION_MFA] = True
        registrar_acceso(u)
        registrar("acceso.exitoso", actor=f"usuario:{u.username}", objeto=u, request=request, datos={"mfa": True})
        return Response({"perfil": perfil(u, request)})


# ============================================================================================ con sesión

class LogoutView(APIView):
    roles = "autenticado"

    def post(self, request):
        registrar("acceso.salida", objeto=request.user, request=request)
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class YoView(APIView):
    roles = "autenticado"

    def get(self, request):
        return Response(perfil(request.user, request))


class CambioContrasenaSerializer(serializers.Serializer):
    actual = serializers.CharField(max_length=128)
    nueva = serializers.CharField(max_length=128)


class CambiarContrasenaView(APIView):
    """POST /api/cuentas/contrasena/ {actual, nueva}. La sesión sigue abierta; las demás se cierran."""

    roles = "autenticado"
    throttle_classes = [LoginThrottle]

    def post(self, request):
        s = CambioContrasenaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        u = request.user
        if not u.check_password(s.validated_data["actual"]):
            registrar_fallo(u, request)
            return Response({"detail": "La contraseña actual no es correcta"}, status=status.HTTP_400_BAD_REQUEST)
        nueva = s.validated_data["nueva"]
        if nueva == s.validated_data["actual"]:
            return Response({"detail": "La nueva contraseña debe ser distinta de la actual"},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(nueva, u)
        except ValidationError as e:
            return Response({"detail": " ".join(e.messages)}, status=status.HTTP_400_BAD_REQUEST)
        u.set_password(nueva)
        u.save(update_fields=["password"])
        update_session_auth_hash(request, u)
        registrar("usuario.contrasena_cambiada", objeto=u, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ============================================================================================ administración

def _resumen(u: Usuario) -> dict:
    return {"id": str(u.pk), "numero_empleado": u.username, "nombre_completo": u.nombre_completo(),
            "correo": u.email, "roles": roles_de(u), "activo": u.is_active, "totp": u.totp_confirmado,
            "bloqueada": bloqueada(u), "contrasena_temporal": u.debe_cambiar_contrasena}


class PersonalAccionView(APIView):
    """POST /api/cuentas/personal/{numero}/{accion}/ — recuperar acceso. Solo ADMIN con TOTP; nunca sobre sí mismo.

    restablecer-contrasena → {temporal, vence} (se muestra UNA vez) · restablecer-totp · desbloquear ·
    desactivar · activar
    """

    roles = [ADMIN]

    def post(self, request, numero: str, accion: str):
        u = Usuario.objects.filter(username=numero).first()
        if u is None:
            return Response({"detail": "No existe esa cuenta"}, status=status.HTTP_404_NOT_FOUND)
        extra = {}
        try:
            if accion == "restablecer-contrasena":
                extra["temporal"] = restablecer_contrasena(u, request.user, request)
            elif accion == "restablecer-totp":
                restablecer_totp(u, request.user, request)
            elif accion == "desbloquear":
                desbloquear(u, request.user, request)
            elif accion in ("desactivar", "activar"):
                cambiar_activo(u, accion == "activar", request.user, request)
            else:
                return Response({"detail": "Acción desconocida"}, status=status.HTTP_404_NOT_FOUND)
        except ErrorCuenta as e:
            return _error(e)
        u.refresh_from_db()
        if u.contrasena_temporal_vence:
            extra["vence"] = u.contrasena_temporal_vence.isoformat()
        return Response({**_resumen(u), **extra})


class PersonalListaView(APIView):
    """GET /api/cuentas/personal/?q= → cuentas que coinciden por número, nombre o correo (máx. 50)."""

    roles = [ADMIN]

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        cuentas = Usuario.objects.prefetch_related("groups").order_by("username")
        if q:
            cuentas = cuentas.filter(Q(username__icontains=q) | Q(first_name__icontains=q)
                                     | Q(apellido_paterno__icontains=q) | Q(email__icontains=q))
        return Response({"roles_disponibles": {r: ROLES[r] for r in sorted(PERSONAL)},
                         "cuentas": [_resumen(u) for u in cuentas[:50]]})


class RolesSerializer(serializers.Serializer):
    roles = serializers.ListField(child=serializers.CharField(max_length=30), allow_empty=True, max_length=10)


class PersonalRolesView(APIView):
    """PUT /api/cuentas/personal/{numero}/roles/ {roles: [...]} → deja exactamente esos roles de personal."""

    roles = [ADMIN]

    def put(self, request, numero: str):
        u = Usuario.objects.filter(username=numero).first()
        if u is None:
            return Response({"detail": "No existe esa cuenta"}, status=status.HTTP_404_NOT_FOUND)
        s = RolesSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            asignar_roles_personal(u, s.validated_data["roles"], request.user, request)
        except ErrorCuenta as e:
            return _error(e)
        return Response(_resumen(u))
