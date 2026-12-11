from django.urls import path

from . import views

urlpatterns = [
    path("expedientes/mio/", views.MiExpedienteView.as_view()),
    path("expedientes/mio/enviar/", views.EnviarView.as_view()),
    path("expedientes/mio/datos/", views.MisDatosView.as_view()),
    path("expedientes/mio/consentimiento-biometrico/", views.ConsentimientoBiometricoView.as_view()),
    path("expedientes/mio/certificado/", views.MiCertificadoView.as_view()),
    path("expedientes/", views.ListaView.as_view()),
    path("expedientes/<uuid:pk>/", views.DetalleView.as_view()),
    path("expedientes/<uuid:pk>/transicion/", views.TransicionView.as_view()),
]
