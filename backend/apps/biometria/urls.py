from django.urls import path

from . import views

urlpatterns = [
    path("biometria/catalogo/", views.CatalogoView.as_view()),
    path("expedientes/<uuid:pk>/biometria/", views.EnrolamientosView.as_view()),
    path("ventanilla/", views.VentanillaView.as_view()),
    path("ventanilla/<uuid:pk>/comparar/", views.CompararView.as_view()),
    path("ventanilla/<uuid:pk>/certificado/", views.EmitirView.as_view()),
]
