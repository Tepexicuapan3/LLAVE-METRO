from rest_framework.permissions import BasePermission

from .roles import PERSONAL, tiene_rol

# Clave de sesión que solo se pone tras verificar el TOTP (views.VerificarTotpView)
SESION_MFA = "mfa"


class TieneRol(BasePermission):
    """Cerrado por defecto: una vista sin `roles` no deja pasar a nadie.

    - `roles = [...]`: el usuario necesita al menos uno. Si son roles de PERSONAL, además la sesión debe haber
      pasado por el TOTP: a un titular con sesión abierta al que le dan un rol no le sirve hasta volver a entrar.
    - `roles = "autenticado"`: basta con sesión iniciada.
    - Vistas públicas declaran `permission_classes = [AllowAny]` explícitamente.
    """

    message = "No tienes el rol necesario para esta operación."

    def has_permission(self, request, view):
        roles = getattr(view, "roles", None)
        if not request.user or not request.user.is_authenticated or not roles:
            return False
        if roles == "autenticado":
            return True
        if not tiene_rol(request.user, *roles):
            return False
        if set(roles) & PERSONAL and not request.session.get(SESION_MFA):
            self.message = "Esta operación requiere iniciar sesión con tu código TOTP."
            return False
        return True
