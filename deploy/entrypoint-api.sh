#!/bin/sh
# Arranque del backend: estáticos del /admin al volumen que sirve Nginx, y gunicorn.
# Las migraciones NO corren solas: se aplican a mano (deploy/README.md §5), para controlar cuándo cambia la base.
set -eu

python manage.py collectstatic --noinput >/dev/null

# --forwarded-allow-ips: solo Nginx llega a este puerto (red interna de compose)
exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers "${GUNICORN_WORKERS:-3}" \
  --threads "${GUNICORN_THREADS:-2}" \
  --timeout 60 \
  --worker-tmp-dir /dev/shm \
  --forwarded-allow-ips "*" \
  --access-logfile -
