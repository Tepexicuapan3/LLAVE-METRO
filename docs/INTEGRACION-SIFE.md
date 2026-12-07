# Integración con SIFE-STC

> **Entorno de PRUEBAS.** Certificados de laboratorio sin validez jurídica.

LLAVE METRO hace el papel de **AC externa** para SIFE (`D:\FIRMA-ELECTRONICA`), el mismo papel que SIFE ya probó con
su AC externa simulada. SIFE no necesita código nuevo: solo confiar en la raíz de LLAVE METRO.

```
LLAVE METRO                                              SIFE-STC
 1. trámite → navegador genera .key + CSR → .cer
 2. /pki/raiz.cer ──────── se instala UNA vez ────────►  SIFE_RAICES_EXTERNAS
 3. 10002.cer + ac-emisora.cer ── el titular los lleva ►  oficial: registrar .cer (valida cadena + OCSP)
                                                          titular: activar con su .key (prueba de posesión)
 4. /pki/ocsp ◄─────────── antes de CADA firma ─────────  firma LOCAL: la .key se abre en el navegador
                                                          PAdES B-LT (OCSP incrustado + sello de tiempo)
 5. revocar ──► OCSP "revoked" ◄─── siguiente firma ────  SIFE rechaza; lo ya firmado sigue válido
```

## Configuración (una vez)

En LLAVE METRO:

```powershell
cd D:\LLAVE_METRO\backend
..\venv\Scripts\python manage.py crear_ac
..\venv\Scripts\python manage.py exportar_raiz --a D:\secretos-dev\raices\llave-metro-raiz.cer
```

En SIFE (`backend\.env`) y reiniciar el backend:

```
SIFE_RAICES_EXTERNAS=D:\secretos-dev\raices\llave-metro-raiz.cer
```

Se usa un **archivo**, no la URL: si LLAVE METRO está apagado cuando arranca SIFE, SIFE arranca igual.

> **Disponibilidad (contrato C2):** SIFE consulta el OCSP de LLAVE METRO antes de cada firma en modo estricto.
> Si LLAVE METRO no responde, **nadie con un certificado de LLAVE METRO puede firmar** en SIFE.

## Para cada titular

1. En LLAVE METRO: trámite aprobado → **Generar mi firma** → descarga `10002.key`, `10002.cer`, `ac-emisora.cer`.
2. En SIFE, el oficial: Panel › Certificados › Emitir → "LOCAL con certificado de AC externa", con `10002.cer` y
   `ac-emisora.cer` (o `manage.py emitir_certificado 10002 --modalidad LOCAL --certificado … --cadena …`).
3. En SIFE, el titular: Mi firma → Activar → elige su `10002.key` y escribe su contraseña.
4. Firma desde la Bandeja o desde la ventana "Firmar con SIFE" con `.cer` + `.key` + contraseña.

## Prueba de punta a punta (2026-12-07) ✅

Hecha con servidores reales (LLAVE METRO en :8599, SIFE en :8198), bases y carpetas descartables, y la llave
generada por **el código del portal** (`frontend/src/lib/llave.ts`) con WebCrypto.

| # | Paso | Resultado |
|---|---|---|
| 1 | Llave + CSR con el código del navegador | `10002.key` (PBES2/AES-256) y `10002.csr` |
| 2 | Trámite en LLAVE METRO: registro → validación presencial → aprobación (otra persona) → CSR con reautenticación | `CERTIFICADO_EMITIDO`, serie `1849356230…` |
| 3 | SIFE registra el `.cer` (cadena + OCSP en vivo contra LLAVE METRO) | Certificado LOCAL `PENDIENTE`, misma serie |
| 4 | El titular activa con su `.key` | `ACTIVO (posesión de la llave comprobada)` |
| 5 | Un sistema crea el oficio por la API v1 (HMAC) y el titular firma | Solicitud `COMPLETADA` |
| 6 | `validar_pdf` | **VÁLIDO · B-LT** · emisor `LLAVE METRO AC EMISORA` · íntegra, confiable, no revocado |
| 7 | LLAVE METRO revoca (`perdida_medio`); llega otro oficio | SIFE: **"Tu certificado no es válido en la AC que lo emitió: revocado"** |
| 8 | Se vuelve a validar el oficio del paso 6 | **válida (al momento del sello de tiempo)** · "revocado DESPUÉS de firmar" |

## Pendientes en SIFE (cambios chicos, recomendados)

| # | Qué | Por qué |
|---|---|---|
| S1 | `pades/validacion.py:34` lee el número de empleado de `serialNumber`. Debe preferir `UID` (0.9.2342.19200300.100.1.1) y usar `serialNumber` solo si no hay UID | LLAVE METRO (y el SAT, y probablemente la ADIP) ponen la **CURP** en `serialNumber`: hoy el PDF muestra `#RACJ800101HDFMRS05` en vez de `#10002`. No afecta la validez |
| S2 | `certificados/servicios.py: importar_externo` no comprueba que el `.cer` sea del firmante. Exigir `UID` = `numero_empleado` cuando el certificado traiga UID | Hoy el oficial podría asociarle a una persona el certificado de otra |
