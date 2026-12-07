from django.urls import path

from . import api

urlpatterns = [
    path("certificados/mios/", api.MisCertificadosView.as_view()),
    path("certificados/<uuid:pk>/descargar/", api.DescargarView.as_view()),
    path("certificados/<uuid:pk>/revocar/", api.RevocarView.as_view()),
    path("certificados/renovacion/reto/", api.RetoRenovacionView.as_view()),
    path("certificados/renovacion/", api.RenovarView.as_view()),
]
