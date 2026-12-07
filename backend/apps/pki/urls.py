from django.urls import path, re_path

from . import views

urlpatterns = [
    re_path(r"^(?P<cual>raiz|emisora|ocsp)\.(?P<formato>cer|pem)$", views.certificado_ac),
    re_path(r"^crl/(?P<cual>raiz|emisora)\.crl$", views.crl),
    path("ocsp", views.ocsp_post),
    re_path(r"^ocsp/(?P<peticion>.+)$", views.ocsp_get),
]
