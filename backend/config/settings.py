"""LLAVE METRO. Todo se configura por variables de entorno (archivo backend/.env, fuera del repo)."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(nombre: str, defecto: bool = False) -> bool:
    return os.getenv(nombre, "1" if defecto else "0").lower() in {"1", "true", "yes", "si"}


def lista_env(nombre: str, defecto: str) -> list[str]:
    """Lista separada por comas del .env, sin espacios ni elementos vacíos ("a, b" == "a,b")."""
    return [x.strip() for x in os.getenv(nombre, defecto).split(",") if x.strip()]


ENTORNO = os.getenv("LLAVE_ENTORNO", "PRUEBAS")
DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG or ENTORNO != "PRUEBAS":
        raise RuntimeError("DJANGO_SECRET_KEY es obligatoria fuera de PRUEBAS o con DJANGO_DEBUG=0")
    SECRET_KEY = "dev-llave-metro-insegura-no-usar-fuera-de-pruebas"
ALLOWED_HOSTS = lista_env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    "apps.cuentas",
    "apps.salud",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

if os.getenv("POSTGRES_DB"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["POSTGRES_DB"],
        "USER": os.getenv("POSTGRES_USER", "llave"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
        "HOST": os.getenv("POSTGRES_HOST", "localhost"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3",
                             "NAME": os.getenv("LLAVE_SQLITE") or BASE_DIR / "db.sqlite3"}}

# Usuario propio con UUID desde la primera migración: cambiarlo después obliga a rehacer la base.
AUTH_USER_MODEL = "cuentas.Usuario"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# El portal llega por el proxy de Vite (mismo origen); CORS solo para casos explícitos.
CORS_ALLOWED_ORIGINS = lista_env("CORS_ORIGINS", "http://localhost:5175")
CSRF_TRUSTED_ORIGINS = lista_env("CSRF_ORIGINS", "http://localhost:5175")
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = int(os.getenv("LLAVE_SESION_MINUTOS", "30")) * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SEGUNDOS", "31536000"))

REST_FRAMEWORK = {
    "NUM_PROXIES": int(os.getenv("LLAVE_PROXIES", "0")),
    # El portal usa la sesión de Django (cookie HttpOnly + CSRF), sin tokens en el navegador.
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    # Cerrado por defecto: cada vista declara quién puede entrar.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "LLAVE METRO · API",
    "DESCRIPTION": "Trámite de firma electrónica del STC. ENTORNO DE PRUEBAS: certificados sin validez jurídica.",
    "VERSION": "0.1.0",
    # drf-spectacular lo sirve público por defecto: aquí solo con sesión
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAuthenticated"],
}

# --- LLAVE METRO ---------------------------------------------------------------------------------
LLAVE = {
    "ENTORNO": ENTORNO,
    "VERSION": "0.1.0",
    # URL con la que OTROS (SIFE, OpenSSL, Adobe) llegan a este backend. Queda GRABADA en cada certificado
    # emitido (OCSP y CRL): se elige una vez y no se cambia.
    "URL_PUBLICA": os.getenv("LLAVE_URL_PUBLICA", "http://localhost:8500"),
    # Datos de la AC de laboratorio, FUERA del repositorio (fase 4).
    "AC_DATOS": os.getenv("LLAVE_AC_DATOS", str(BASE_DIR.parent.parent / "secretos-dev" / "llave-metro-ac")),
}
