# LLAVE METRO · Instalación en Rocky Linux 9 con Podman

> **Entorno de PRUEBAS** mientras la AC sea de laboratorio (decisión I-1). Esta guía deja el servicio en un servidor,
> con HTTPS, arranque automático y respaldos cifrados.

```
             443 HTTPS                       80 HTTP (solo /pki/: OCSP y CRL)
                │                               │
          ┌─────▼───────────────────────────────▼─────┐
          │ llave-metro-web  (Nginx + portal)          │  red "web"
          └─────┬──────────────────────────────────────┘
                │ /api, /pki, /admin
          ┌─────▼──────────────┐       ┌──────────────────┐
          │ llave-metro-api    │──────►│ llave-metro-db   │  red "interna" (sin salida a Internet)
          │ gunicorn · Django  │       │ PostgreSQL 16    │
          └────────────────────┘       └──────────────────┘
   volúmenes: llave-metro-pgdata · llave-metro-ac (¡respaldar!) · llave-metro-static
```

Todo corre **sin root** (Podman rootless), sin `privileged`, sin montar el socket de Podman, con SELinux en
**enforcing**. La base no publica puertos.

## 1. El servidor (como administrador, una vez)

```bash
sudo dnf install -y epel-release
sudo dnf install -y podman podman-compose git gnupg2
getenforce                                   # debe decir Enforcing

# Usuario dedicado que corre los contenedores
sudo useradd --create-home llave
sudo loginctl enable-linger llave            # sus servicios siguen vivos sin sesión abierta

# Podman sin root no puede abrir puertos < 1024 por defecto: se permite desde el 80
echo 'net.ipv4.ip_unprivileged_port_start=80' | sudo tee /etc/sysctl.d/90-puertos.conf
sudo sysctl --system

sudo firewall-cmd --permanent --add-service=http --add-service=https
sudo firewall-cmd --reload

# Configuración y secretos FUERA del repositorio
sudo mkdir -p /etc/llave-metro/tls
sudo chown -R llave:llave /etc/llave-metro
sudo chmod 700 /etc/llave-metro
```

## 2. Certificado TLS del dominio

Copia el certificado institucional del dominio (con su cadena) y su llave:

```bash
sudo -iu llave
cp fullchain.pem /etc/llave-metro/tls/fullchain.pem
cp privkey.pem   /etc/llave-metro/tls/privkey.pem
chmod 600 /etc/llave-metro/tls/privkey.pem
```

## 3. Código y configuración (como `llave`)

```bash
git clone https://github.com/Tepexicuapan3/LLAVE-METRO.git ~/LLAVE_METRO
cd ~/LLAVE_METRO/deploy
cp db.env.example    /etc/llave-metro/db.env
cp llave.env.example /etc/llave-metro/llave.env
cp web.env.example   /etc/llave-metro/web.env
chmod 600 /etc/llave-metro/*.env
vi /etc/llave-metro/db.env /etc/llave-metro/llave.env /etc/llave-metro/web.env   # reemplaza cada <…>
```

⚠ `LLAVE_URL_PUBLICA` queda **grabada en todos los certificados**. Ponla bien **antes** del paso 5.

## 4. Construir y levantar

```bash
cd ~/LLAVE_METRO/deploy
podman-compose build
podman-compose up -d
podman-compose ps                            # db y api "healthy" en ~30 s
```

## 5. Base, AC y primer administrador (una vez)

```bash
podman-compose exec api python manage.py migrate
podman-compose exec api python manage.py createcachetable      # límites por minuto compartidos (LLAVE_CACHE=bd)
podman-compose exec api python manage.py crear_personal 90001 --nombre "<Nombre>" --apellido-paterno "<Apellido>" --roles ADMIN
podman-compose exec api python manage.py crear_ac               # pide la contraseña de la RAÍZ: guárdala FUERA del servidor
podman-compose exec api python manage.py exportar_raiz --a /tmp/llave-metro-raiz.cer
podman cp llave-metro-api:/tmp/llave-metro-raiz.cer ~/llave-metro-raiz.cer   # se lleva a SIFE (SIFE_RAICES_EXTERNAS)
```

Comprueba:

```bash
curl -s https://llave.<dominio>/api/salud/                     # {"estado":"ok",...}
curl -s -o /dev/null -w "%{http_code}\n" http://llave.<dominio>/pki/raiz.cer   # 200 por HTTP (no redirige)
curl -s -o /dev/null -w "%{http_code}\n" http://llave.<dominio>/              # 301 a HTTPS
```

## 6. Arranque automático

```bash
mkdir -p ~/.config/systemd/user
cp ~/LLAVE_METRO/deploy/systemd/* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now llave-metro.service
```

## 7. Respaldos cifrados (base + AC)

```bash
# Clave del respaldo: guárdala TAMBIÉN fuera del servidor; sin ella no se restaura
python3 -c "import secrets; print(secrets.token_urlsafe(32))" > /etc/llave-metro/respaldo.clave
chmod 600 /etc/llave-metro/respaldo.clave
chmod +x ~/LLAVE_METRO/deploy/respaldar.sh ~/LLAVE_METRO/deploy/restaurar.sh
~/LLAVE_METRO/deploy/respaldar.sh                               # prueba manual
systemctl --user enable --now llave-metro-respaldo.timer        # diario a las 02:30, guarda 30 días
```

Copia `~/respaldos/llave-metro/` a otro equipo o almacenamiento: un respaldo en el mismo disco no protege de perder
el disco. **Prueba restaurar** al menos una vez (en otro servidor): `CLAVE_RESPALDO=… ./restaurar.sh <archivo>`.

## 8. Actualizar a una versión nueva

```bash
cd ~/LLAVE_METRO && git pull
cd deploy && podman-compose build && podman-compose up -d
podman-compose exec api python manage.py migrate
```

## 9. Si algo falla

| Síntoma | Revisa |
|---|---|
| `bind: permission denied` en el puerto 80/443 | El `sysctl` del paso 1 |
| `Permission denied` al leer `/etc/llave-metro/tls` | SELinux: el volumen lleva `:Z`; que el dueño sea `llave` |
| 400 Bad Request | `DJANGO_ALLOWED_HOSTS` no coincide con el dominio |
| 403 CSRF al entrar | `CSRF_ORIGINS=https://llave.<dominio>` |
| "La AC nació con la URL …" | Cambiaste `LLAVE_URL_PUBLICA` después de `crear_ac` |
| SIFE no puede firmar | ¿SIFE alcanza `http://llave.<dominio>/pki/ocsp`? Sin OCSP no hay firma |
| Ver errores | `podman-compose logs -f api` · `podman-compose logs -f web` |
