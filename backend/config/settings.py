"""LLAVE METRO. Todo se configura por variables de entorno (archivo backend/.env, fuera del repo)."""

import os
import sys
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
    "apps.auditoria",
    "apps.cuentas",
    "apps.expedientes",
    "apps.pki",
    "apps.salud",
    "apps.biometria",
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
# Producción: `collectstatic` deja aquí los estilos del /admin y Nginx los sirve (deploy/nginx.conf.template)
STATIC_ROOT = os.getenv("LLAVE_STATIC_ROOT") or BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# El portal llega por el proxy de Vite (mismo origen); CORS solo para casos explícitos.
CORS_ALLOWED_ORIGINS = lista_env("CORS_ORIGINS", "http://localhost:5175")
CSRF_TRUSTED_ORIGINS = lista_env("CSRF_ORIGINS", "http://localhost:5175")
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = int(os.getenv("LLAVE_SESION_MINUTOS", "30")) * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = True  # vence por inactividad, no a media operación

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SEGUNDOS", "31536000"))

# Proxies de confianza delante del backend (Nginx). Con 0 se ignora X-Forwarded-For, que cualquiera puede inventar
PROXIES = int(os.getenv("LLAVE_PROXIES", "0"))

REST_FRAMEWORK = {
    "NUM_PROXIES": PROXIES,
    # El portal usa la sesión de Django (cookie HttpOnly + CSRF), sin tokens en el navegador.
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    # Cerrado por defecto: cada vista declara sus roles (apps/cuentas/permisos.py)
    "DEFAULT_PERMISSION_CLASSES": ["apps.cuentas.permisos.TieneRol"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Por proceso. Con varios procesos en producción: caché compartida (LLAVE_CACHE=bd)
    "DEFAULT_THROTTLE_RATES": {
        "login": os.getenv("LLAVE_LIMITE_LOGIN", "10/min"),
        "totp": os.getenv("LLAVE_LIMITE_TOTP", "10/min"),
        "registro": os.getenv("LLAVE_LIMITE_REGISTRO", "5/min"),
    },
}

if os.getenv("LLAVE_CACHE") == "bd":
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "llave_cache"}}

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
    # Herramientas de PRUEBA (datos_demo, codigo_totp, emitir_laboratorio): solo en una PC de desarrollo. El servidor
    # del piloto también es PRUEBAS (AC de laboratorio), pero con DJANGO_DEBUG=0: ahí NO existen. codigo_totp en el
    # servidor saltaría el segundo factor, y datos_demo crearía administradores con una contraseña publicada.
    # Se calcula aquí (no con settings.DEBUG al usarla) porque el test runner de Django fuerza DEBUG=False.
    "HERRAMIENTAS_PRUEBA": DEBUG,  # los comandos exigen ADEMÁS ENTORNO=PRUEBAS, revisado al usarlos
    "VERSION": "0.1.0",
    # URL con la que OTROS (SIFE, OpenSSL, Adobe) llegan a este backend. Queda GRABADA en cada certificado
    # emitido (OCSP y CRL): se elige una vez y no se cambia.
    "URL_PUBLICA": os.getenv("LLAVE_URL_PUBLICA", "http://localhost:8500"),
    # Datos de la AC de laboratorio, FUERA del repositorio (fase 4).
    "AC_DATOS": os.getenv("LLAVE_AC_DATOS", str(BASE_DIR.parent.parent / "secretos-dev" / "llave-metro-ac")),
    # Cifra las llaves de la emisora y del OCSP (las que usa el servidor). La de la RAÍZ tiene otra contraseña que
    # el servidor nunca conoce: se pide en la terminal (crear_ac, renovar_crl_raiz).
    "AC_CLAVE": os.getenv("LLAVE_AC_CLAVE", "") or ("dev-llave-metro-ac-sin-validez" if ENTORNO == "PRUEBAS" else ""),
    "TOTP_EMISOR": os.getenv("LLAVE_TOTP_EMISOR", "LLAVE METRO (pruebas)"),
    # Días antes del vencimiento desde los que se puede renovar con la llave vigente (sin cita presencial)
    "RENOVACION_DIAS": int(os.getenv("LLAVE_RENOVACION_DIAS", "30")),
    # Tiempo entre la contraseña correcta y el código TOTP del personal
    "PENDIENTE_TOTP_SEGUNDOS": 300,
    # Versión del aviso de privacidad que se acepta al registrarse (cambiarla obliga a aceptar la nueva, fase 3)
    "AVISO_VERSION": os.getenv("LLAVE_AVISO_VERSION", "2026.2-PRUEBAS"),
    # Cifrado en reposo (config/cifrado.py): la PRIMERA cifra y todas descifran. Obligatorio fuera de PRUEBAS.
    "LLAVES_CIFRADO": lista_env("LLAVE_LLAVES_CIFRADO", ""),
    # Emisión PRESENCIAL (docs/PLAN-EMISION-BIOMETRICA.md): validar identidad exige evidencia del documento y
    # enrolamiento biométrico; la firma solo se genera en la ventanilla tras una comparación 1:1 que coincide.
    # Encendida siempre; las pruebas automáticas viejas la apagan (las de biometría la prenden).
    "EMISION_PRESENCIAL": env_bool("LLAVE_EMISION_PRESENCIAL", "test" not in sys.argv),
    # Comparador biométrico: "simulado" (solo PRUEBAS). Los drivers reales llegan con los lectores.
    "BIOMETRIA_DRIVER": os.getenv("LLAVE_BIOMETRIA_DRIVER", "simulado"),
    "BIOMETRIA_VIDA_SEGUNDOS": 300,  # una comparación que coincide sirve 5 minutos y una sola vez
    "BIOMETRIA_MAX_FALLOS": 3,  # NO_COINCIDE por expediente en 15 minutos antes de bloquear la ventanilla
}

if ENTORNO != "PRUEBAS" and not LLAVE["LLAVES_CIFRADO"]:
    raise RuntimeError("LLAVE_LLAVES_CIFRADO es obligatoria fuera de PRUEBAS (los secretos TOTP irían en claro)")
if ENTORNO != "PRUEBAS" and LLAVE["BIOMETRIA_DRIVER"] == "simulado":
    raise RuntimeError("LLAVE_BIOMETRIA_DRIVER=simulado solo existe en PRUEBAS")
if ENTORNO != "PRUEBAS" and not LLAVE["AC_CLAVE"]:
    raise RuntimeError("LLAVE_AC_CLAVE es obligatoria fuera de PRUEBAS")
