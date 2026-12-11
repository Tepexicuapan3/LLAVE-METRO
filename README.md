# LLAVE METRO · Trámite de firma electrónica del STC

> **Entorno de PRUEBAS.** Certificados de laboratorio y datos ficticios: sin validez jurídica.

Sistema para obtener la firma electrónica, **en persona**: el titular se registra y consiente el uso de su
biometría; un **verificador** revisa su identificación y enrola su huella o iris; un **aprobador** autoriza; y en la
**ventanilla** un oficial de emisión compara su huella 1:1. Solo si coincide, el titular escribe SU contraseña y
el navegador de la ventanilla genera la llave privada (`{numero}.key`, cifrada) y la AC emite su certificado
(`{numero}.cer`). Todo se entrega en la **memoria USB** del titular. Con esos archivos firma en **SIFE-STC**
(`D:\FIRMA-ELECTRONICA`), que trata a LLAVE METRO como una AC externa.

> La biometría **no es la llave**: solo autoriza que se genere. Se guarda la plantilla cifrada, nunca imágenes.
> Decisiones y fases: [`docs/PLAN-EMISION-BIOMETRICA.md`](docs/PLAN-EMISION-BIOMETRICA.md).

```
Titular (navegador) ──► frontend (React + TS + Tailwind · :5175) ──► backend (Django + DRF · :8500) ──► PostgreSQL
                         genera .key y CSR aquí                        AC de laboratorio, OCSP, CRL
                                                                            ▲
                                                SIFE-STC (:8100) ───────────┘ consulta OCSP antes de cada firma
```

| Carpeta | Qué es |
|---|---|
| [`backend/`](backend/) | Django 5 + DRF |
| [`frontend/`](frontend/) | React 18 + TypeScript + Vite + Tailwind |
| [`docs/PLAN.md`](docs/PLAN.md) | Decisiones, contrato con SIFE, política criptográfica, modelo de datos y fases |
| [`docs/PRUEBA-COMPLETA.md`](docs/PRUEBA-COMPLETA.md) | **Guía paso a paso**: `.env`, arranque y recorrido completo hasta firmar en SIFE desde una USB |
| [`docs/INTEGRACION-SIFE.md`](docs/INTEGRACION-SIFE.md) | Cómo se conecta con SIFE y la prueba de punta a punta automatizada |
| [`docs/PLAN-EMISION-BIOMETRICA.md`](docs/PLAN-EMISION-BIOMETRICA.md) | Emisión presencial con biometría y ventanilla: decisiones, fases y riesgos |

## Roles

| Rol | Hace | Pantalla |
|---|---|---|
| TITULAR | Se registra, consiente su biometría, envía su trámite, revoca su certificado | Inicio › Mi trámite |
| VERIFICADOR | Revisa la identificación en persona (sin guardar imágenes) y **enrola** huella/iris | `/expedientes` |
| APROBADOR | Autoriza la emisión (no puede ser quien verificó) y revoca | `/expedientes` |
| OFICIAL_EMISION | **Ventanilla**: compara 1:1 y entrega la firma en la USB (no puede ser quien verificó o aprobó) | `/ventanilla` |
| ADMIN | Cuentas y roles; incompatible con verificar, aprobar o emitir | `/personal` |
| AUDITOR | Bitácora y expedientes, solo lectura | `/bitacora` |

## Levantar en desarrollo (Windows, PowerShell)

Una vez:

```powershell
cd D:\LLAVE_METRO
python -m venv backend\venv
.\backend\venv\Scripts\python -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env      # y editarlo (sin POSTGRES_DB usa SQLite)
cd backend; .\venv\Scripts\python manage.py migrate
# Primer administrador (pide la contraseña; el TOTP se configura al entrar por primera vez)
.\venv\Scripts\python manage.py crear_personal 90001 --nombre "Ana" --apellido-paterno "López" --roles ADMIN
# AC de laboratorio (una vez). Pide la contraseña de la RAÍZ: guárdala aparte, el servidor no la conoce
.\venv\Scripts\python manage.py crear_ac
# Raíz para que SIFE confíe en LLAVE METRO (en SIFE: SIFE_RAICES_EXTERNAS=<ese archivo>)
.\venv\Scripts\python manage.py exportar_raiz --a D:\secretos-dev\raices\llave-metro-raiz.cer
cd ..
cd frontend; pnpm install; cd ..
```

Los titulares se registran solos en http://localhost:5175/registro. Los roles del personal (VERIFICADOR, APROBADOR,
OFICIAL_EMISION, AUDITOR) los asigna el ADMIN en **Personal y roles**. Para probar: `.\venv\Scripts\python manage.py
datos_demo` (90001-90005, contraseña `Pruebas-LLAVE-2026`) y `codigo_totp <número>`.

Cada vez (dos terminales):

```powershell
# 1 · backend
cd D:\LLAVE_METRO\backend; .\venv\Scripts\python manage.py runserver 8500
# 2 · portal
cd D:\LLAVE_METRO\frontend; pnpm dev        # http://localhost:5175
```

## Comprobar

```powershell
cd D:\LLAVE_METRO\backend
.\venv\Scripts\python manage.py check
.\venv\Scripts\python manage.py test
curl http://localhost:8500/api/salud/
cd ..\frontend; pnpm exec tsc --noEmit
```

## Respaldo de la base de desarrollo (PostgreSQL)

```powershell
pg_dump -h localhost -U llave -F c -f D:\respaldos\llave_metro_$(Get-Date -Format yyyyMMdd).dump llave_metro
pg_restore -h localhost -U llave -d llave_metro --clean --if-exists D:\respaldos\llave_metro_AAAAMMDD.dump
```

Puertos: backend **8500**, portal **5175** (no chocan con SIFE: 8100, 8300, 8400, 5174).
