from django.urls import path

from . import api

urlpatterns = [
    path("certificados/mios/", api.MisCertificadosView.as_view()),
    path("certificados/<uuid:pk>/descargar/", api.DescargarView.as_view()),
]
