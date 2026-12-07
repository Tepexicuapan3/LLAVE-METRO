from django.urls import path, re_path

from . import views

urlpatterns = [
    path("cuentas/csrf/", views.CsrfView.as_view()),
    path("cuentas/aviso/", views.AvisoPrivacidadView.as_view()),
    path("cuentas/registro/", views.RegistroView.as_view()),
    path("cuentas/login/", views.LoginView.as_view()),
    path("cuentas/totp/alta/", views.AltaTotpView.as_view()),
    path("cuentas/totp/verificar/", views.VerificarTotpView.as_view()),
    path("cuentas/logout/", views.LogoutView.as_view()),
    path("cuentas/yo/", views.YoView.as_view()),
    path("cuentas/contrasena/", views.CambiarContrasenaView.as_view()),
    path("cuentas/personal/", views.PersonalListaView.as_view()),
    path("cuentas/personal/<str:numero>/roles/", views.PersonalRolesView.as_view()),
    path("cuentas/contrasena/temporal/", views.CambiarTemporalView.as_view()),
    re_path(r"^cuentas/personal/(?P<numero>[^/]+)/(?P<accion>restablecer-contrasena|restablecer-totp|desbloquear"
            r"|desactivar|activar)/$", views.PersonalAccionView.as_view()),
]
