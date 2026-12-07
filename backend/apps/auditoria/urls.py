from django.urls import path

from . import views

urlpatterns = [
    path("auditoria/registros/", views.RegistrosView.as_view()),
    path("auditoria/verificar/", views.VerificarView.as_view()),
]
