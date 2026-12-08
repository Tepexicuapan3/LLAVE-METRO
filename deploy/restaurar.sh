#!/usr/bin/env bash
# Restaura un respaldo cifrado de respaldar.sh. REEMPLAZA la base y la carpeta de la AC actuales.
#
#   CLAVE_RESPALDO=/ruta/respaldo.clave ./restaurar.sh /var/backups/llave-metro/llave-metro-AAAAMMDD-HHMMSS.tar.gpg
set -euo pipefail

ARCHIVO="${1:?Uso: ./restaurar.sh <respaldo.tar.gpg>}"
CLAVE="${CLAVE_RESPALDO:-/etc/llave-metro/respaldo.clave}"

read -r -p "Esto REEMPLAZA la base y la AC de LLAVE METRO con $ARCHIVO. Escribe RESTAURAR para continuar: " ok
[ "$ok" = "RESTAURAR" ] || { echo "Cancelado"; exit 1; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
gpg --batch --pinentry-mode loopback --passphrase-file "$CLAVE" -d "$ARCHIVO" | tar -C "$tmp" -xf -

cd "$(dirname "$0")"
podman-compose stop api web
podman volume import llave-metro-ac "$tmp/ac.tar"
podman exec -i llave-metro-db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < "$tmp/base.dump"
podman-compose start api web
echo "Restaurado. Revisa: curl -s https://\$LLAVE_DOMINIO/api/salud/"
