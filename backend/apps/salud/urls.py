from django.urls import path

from apps.salud.views import salud

urlpatterns = [
    path("salud/", salud, name="salud"),
]
