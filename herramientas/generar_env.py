"""Genera backend\\.env de DESARROLLO con secretos al azar (lo corres TÚ, una vez). No imprime ningún secreto.

    python herramientas\\generar_env.py                       # pregunta la contraseña de tu PostgreSQL
    python herramientas\\generar_env.py --forzar              # lo regenera (respalda el anterior en .env.bak)
    python herramientas\\generar_env.py --pg-base llave_metro --pg-usuario llave --pg-host localhost

Los secretos nacen aquí y solo viven en backend\\.env (que está en .gitignore): nunca pasan por la terminal, el chat
ni el repositorio.
"""

import argparse
import getpass
import secrets
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "backend" / ".env"
SECRETOS = RAIZ.parent / "secretos-dev"


def azar(n: int = 48) -> str:
    return secrets.token_urlsafe(n)


def fernet() -> str:
    import base64

    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--forzar", action="store_true", help="Sobrescribe backend\\.env (guarda el anterior en .env.bak)")
    ap.add_argument("--pg-base", default="llave_metro")
    ap.add_argument("--pg-usuario", default="llave")
    ap.add_argument("--pg-host", default="localhost")
    ap.add_argument("--pg-puerto", default="5432")
    a = ap.parse_args()

    if DESTINO.exists() and not a.forzar:
        sys.exit(f"Ya existe {DESTINO}. Usa --forzar para regenerarlo (el anterior queda en .env.bak).\n"
                 "OJO: con una LLAVE_AC_CLAVE nueva, una AC ya creada no se puede abrir.")
    if DESTINO.exists():
        shutil.copy2(DESTINO, DESTINO.with_suffix(".env.bak") if DESTINO.suffix else DESTINO.parent / ".env.bak")

    pw = getpass.getpass(f"Contraseña del usuario «{a.pg_usuario}» de PostgreSQL (no se muestra): ")
    if not pw:
        sys.exit("La contraseña de PostgreSQL no puede ir vacía")

    contenido = f"""# LLAVE METRO · desarrollo en la terminal. Generado por herramientas/generar_env.py. NO subir a git.
LLAVE_ENTORNO=PRUEBAS
# 1 = PC de desarrollo: habilita datos_demo y codigo_totp (en el servidor va 0)
DJANGO_DEBUG=1
DJANGO_SECRET_KEY={azar()}
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

POSTGRES_DB={a.pg_base}
POSTGRES_USER={a.pg_usuario}
POSTGRES_PASSWORD={pw}
POSTGRES_HOST={a.pg_host}
POSTGRES_PORT={a.pg_puerto}

# Queda GRABADA en los certificados (SIFE consulta aquí el OCSP). 127.0.0.1 y no "localhost": en Windows
# "localhost" puede ir por IPv6 y runserver no escucha ahí. No la cambies después de crear_ac.
LLAVE_URL_PUBLICA=http://127.0.0.1:8500
LLAVE_AC_DATOS={SECRETOS / 'llave-metro-ac'}
# Cifra las llaves de la emisora y del OCSP. Si la pierdes, la AC no abre: está respaldada solo en este archivo.
LLAVE_AC_CLAVE={azar()}
# Cifra el TOTP del personal en la base
LLAVE_LLAVES_CIFRADO={fernet()}

CORS_ORIGINS=http://localhost:5175
CSRF_ORIGINS=http://localhost:5175
LLAVE_SESION_MINUTOS=30
LLAVE_PROXIES=0
LLAVE_TOTP_EMISOR=LLAVE METRO (pruebas)
LLAVE_AVISO_VERSION=2026.1-PRUEBAS
"""
    DESTINO.write_text(contenido, encoding="utf-8")
    print(f"Listo: {DESTINO}  (secretos al azar; no se mostraron)")
    print("Siguiente: cd backend && ..\\venv\\Scripts\\python manage.py migrate")


if __name__ == "__main__":
    main()
