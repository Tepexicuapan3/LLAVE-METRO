# Prueba completa: del trámite en LLAVE METRO a firmar en SIFE desde una USB

> **Entorno de PRUEBAS.** Personas y certificados ficticios, sin validez jurídica.

Objetivo: una persona tramita su firma en LLAVE METRO, guarda su `.cer` y su `.key` (con contraseña) en una memoria
USB, y con esos archivos firma un PDF en SIFE que el validador da como **VÁLIDO B-LT**.

```
LLAVE METRO :5175/:8500                      USB                         SIFE :5174/:8100
 registro → verificación → aprobación  ──►  10002.key  ──────────────►  activar firma (prueba de posesión)
 "Generar mi firma" (llave en el navegador)  10002.cer  ──── oficial ──►  registrar certificado
                                             ac-emisora.cer              firmar un PDF → /validar
```

## 0. Una sola vez: preparar

### Bases en PostgreSQL

```sql
CREATE ROLE llave LOGIN PASSWORD '<contraseña-llave>';
CREATE DATABASE llave_metro OWNER llave;
-- SIFE: si ya tienes sife_stc, sáltalo
CREATE ROLE sife LOGIN PASSWORD '<contraseña-sife>';
CREATE DATABASE sife_stc OWNER sife;
```

### `D:\LLAVE_METRO\backend\.env`

```ini
LLAVE_ENTORNO=PRUEBAS
DJANGO_DEBUG=1
DJANGO_SECRET_KEY=<secreto>
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
POSTGRES_DB=llave_metro
POSTGRES_USER=llave
POSTGRES_PASSWORD=<contraseña-llave>
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
# 127.0.0.1 y no "localhost": SIFE consulta aquí el OCSP, y en Windows "localhost" puede ir por IPv6 (::1),
# donde runserver no escucha. Queda GRABADA en los certificados: fíjala ANTES de crear_ac.
LLAVE_URL_PUBLICA=http://127.0.0.1:8500
LLAVE_AC_DATOS=D:\secretos-dev\llave-metro-ac
LLAVE_AC_CLAVE=<secreto>
CORS_ORIGINS=http://localhost:5175
CSRF_ORIGINS=http://localhost:5175
```

Cada `<secreto>`: `python -c "import secrets; print(secrets.token_urlsafe(48))"` (uno distinto para cada uno).

### En `D:\FIRMA-ELECTRONICA\backend\.env` agrega (o confirma)

```ini
SIFE_MODALIDADES=LOCAL
SIFE_EMISION_LOCAL_PROPIA=0
SIFE_TOTP_FIRMANTES=0
SIFE_LLAVE_METRO_URL=http://localhost:5175
SIFE_RAICES_EXTERNAS=D:\secretos-dev\raices\llave-metro-raiz.cer
```

### Instalar y crear datos

```powershell
# LLAVE METRO
cd D:\LLAVE_METRO
python -m venv venv
.\venv\Scripts\pip install -r backend\requirements.txt
cd backend
..\venv\Scripts\python manage.py migrate
..\venv\Scripts\python manage.py datos_demo          # personal: 90001 ADMIN, 90002 verificador, 90003 aprobador
..\venv\Scripts\python manage.py crear_ac            # pide la contraseña de la RAÍZ (guárdala aparte)
..\venv\Scripts\python manage.py exportar_raiz --a D:\secretos-dev\raices\llave-metro-raiz.cer
cd ..\frontend; pnpm install

# SIFE
cd D:\FIRMA-ELECTRONICA\backend
..\venv\Scripts\python manage.py migrate
..\venv\Scripts\python manage.py datos_demo          # firmantes 10001, 10002, 10003 y admin.sife (oficial)
```

## 1. Levantar (4 terminales)

```powershell
cd D:\LLAVE_METRO\backend;      ..\venv\Scripts\python manage.py runserver 8500
cd D:\LLAVE_METRO\frontend;     pnpm dev                                          # http://localhost:5175
cd D:\FIRMA-ELECTRONICA\backend; ..\venv\Scripts\python manage.py runserver 8100
cd D:\FIRMA-ELECTRONICA\frontend; pnpm dev                                        # http://localhost:5174
```

Usa una **ventana InPrivate (o un perfil del navegador) por persona**: si no, las sesiones se pisan. Abre los portales
con **`localhost`**, no con `127.0.0.1` (la llave del navegador y el CSRF lo exigen).

Códigos TOTP sin celular: `python manage.py codigo_totp <número>` (en la carpeta `backend` de cada proyecto).

## 2. Recorrido

| # | Quién · dónde | Qué hace | Debe pasar |
|---|---|---|---|
| 1 | **Titular** · LLAVE `/registro` | Se registra con número **10002** (el mismo que en SIFE), una CURP válida y su correo | Entra; "Mi trámite" en REGISTRADO |
| 2 | Titular · LLAVE | **Enviar a revisión** | EN REVISIÓN |
| 3 | **Verificador 90002** · LLAVE `/entrar` | Contraseña `Pruebas-LLAVE-2026` + `codigo_totp 90002` → Bandeja → abre 10002 → **Validar identidad** (INE, vigente, foto y datos ✔) | IDENTIDAD VALIDADA |
| 4 | **Aprobador 90003** · LLAVE | Igual con su código → **Aprobar emisión** | APROBADO |
| 5 | Titular · LLAVE | **Generar mi firma**: contraseña de la llave ×2 + contraseña de la cuenta | Se descarga `10002.key`; luego `10002.cer`, `ac-emisora.cer`, `LEEME.txt` |
| 6 | Titular | **Copia los 4 archivos a la USB** (`MI_FIRMA_DIGITAL\certificado\` y `\llave_privada\`) y bórralos de Descargas | — |
| 7 | **Oficial** · SIFE `/entrar` | `admin.sife` / `Pruebas-SIFE-2026` + código (la PRIMERA vez: `codigo_totp admin.sife --alta` ANTES de entrar; después, sin `--alta`) → Panel › Certificados › **Registrar certificado**: número 10002, `10002.cer` y `ac-emisora.cer` desde la USB | Certificado PENDIENTE (SIFE validó la cadena y el OCSP de LLAVE METRO) |
| 8 | **Titular** · SIFE | `10002` / `Pruebas-SIFE-2026` (**sin código**) → Mi firma → acepta la política → **Activar** eligiendo `10002.key` **desde la USB** + su contraseña | "Lista para firmar" |
| 9 | Titular · SIFE | **Firmar un PDF**: sube un PDF, recórrelo hasta el final → **Firmar** → `.key` de la USB + contraseña | Descarga el PDF firmado |
| 10 | Cualquiera · SIFE `/validar` | Sube el PDF firmado | **VÁLIDO · B-LT** · `#10002` · emisor LLAVE METRO |

### Comprobaciones extra (si el recorrido pasó)

| Prueba | Debe pasar |
|---|---|
| Firmar un **segundo** PDF antes de 15 minutos | No pide la `.key` ("tu llave está abierta…") |
| Abrir el `.key` con OpenSSL: `openssl pkcs8 -inform DER -in E:\MI_FIRMA_DIGITAL\llave_privada\10002.key -out NUL` | Pide la contraseña y abre |
| Contraseña de la llave equivocada al firmar | "Contraseña incorrecta", nada firmado |
| LLAVE: Mi trámite → **Reportar pérdida o revocar** → firmar otro PDF en SIFE | SIFE **rechaza** ("revocado en su AC"); el PDF del paso 10 **sigue válido** |
| Apagar el backend de LLAVE METRO y firmar | SIFE no firma (sin OCSP no hay firma) |

## 3. Si algo falla

| Síntoma | Causa probable |
|---|---|
| "Generar mi firma" no hace nada / error de WebCrypto | Abriste `127.0.0.1:5175` o una IP: usa `localhost:5175` |
| 403 "CSRF" al entrar en LLAVE | Mismo caso; o `CSRF_ORIGINS` no coincide con la URL del portal |
| SIFE: "No hay raíces externas autorizadas" | Falta `SIFE_RAICES_EXTERNAS` o no reiniciaste el backend de SIFE |
| SIFE: "no es de una AC autorizada" / error de revocación | El backend de LLAVE (:8500) está apagado, o `LLAVE_URL_PUBLICA` no es alcanzable desde SIFE |
| SIFE: "Este certificado es del número X" | Te registraste en LLAVE con otro número: debe ser el mismo del firmante en SIFE |
| "La AC nació con la URL …" | Cambiaste `LLAVE_URL_PUBLICA` después de `crear_ac`: regrésala, o crea otra AC en otra carpeta |

Anota cada falla con: paso, qué esperabas, qué viste y una captura.
