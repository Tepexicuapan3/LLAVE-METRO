#!/usr/bin/env bash
# Respaldo CIFRADO de LLAVE METRO: base de datos + carpeta de la AC (sin la AC, los certificados emitidos quedan
# huérfanos: no se pueden revocar ni renovar su CRL). Lo corre el timer llave-metro-respaldo (README §7).
#
#   CLAVE_RESPALDO=/etc/llave-metro/respaldo.clave DESTINO=/var/backups/llave-metro ./respaldar.sh
#
# La clave del respaldo se guarda APARTE del servidor (sobre cerrado / gestor de secretos): sin ella no se restaura.
set -euo pipefail

DESTINO="${DESTINO:-/var/backups/llave-metro}"
CLAVE="${CLAVE_RESPALDO:-/etc/llave-metro/respaldo.clave}"
RETENCION_DIAS="${RETENCION_DIAS:-30}"

[ -r "$CLAVE" ] || { echo "No puedo leer la clave del respaldo: $CLAVE" >&2; exit 1; }
mkdir -p "$DESTINO"
fecha="$(date +%Y%m%d-%H%M%S)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

podman exec llave-metro-db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "$tmp/base.dump"
podman volume export llave-metro-ac > "$tmp/ac.tar"

tar -C "$tmp" -cf - base.dump ac.tar \
  | gpg --batch --yes --pinentry-mode loopback --passphrase-file "$CLAVE" \
        --symmetric --cipher-algo AES256 -o "$DESTINO/llave-metro-$fecha.tar.gpg"

find "$DESTINO" -name 'llave-metro-*.tar.gpg' -mtime +"$RETENCION_DIAS" -delete
echo "Respaldo: $DESTINO/llave-metro-$fecha.tar.gpg"
