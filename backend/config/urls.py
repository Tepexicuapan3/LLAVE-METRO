from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.salud.urls")),
    path("api/", include("apps.cuentas.urls")),
    path("api/", include("apps.expedientes.urls")),
    path("api/", include("apps.pki.urls_api")),
    path("api/", include("apps.auditoria.urls")),
    path("api/", include("apps.biometria.urls")),
    path("pki/", include("apps.pki.urls")),
    path("api/esquema/", SpectacularAPIView.as_view(), name="esquema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="esquema"), name="docs"),
]
