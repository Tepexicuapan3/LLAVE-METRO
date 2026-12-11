# LLAVE METRO · Plan

> **Entorno de PRUEBAS.** La AC de LLAVE METRO es de laboratorio: sus certificados no tienen validez jurídica hasta
> que se resuelva el origen de los certificados de producción (decisión I-1 de SIFE: AC propia del STC con facultades
> confirmadas por Jurídico, o FIRMA-CDMX de la ADIP).

## 1. Qué es y qué no es

LLAVE METRO es el **trámite** para obtener la firma electrónica del STC, como el "Certifica" del SAT:

1. La persona se registra y captura sus datos.
2. **Su navegador** genera la llave privada y la solicitud (CSR). Descarga `{numero}.key`, cifrada con **su**
   contraseña. Al servidor solo llega la CSR.
3. Un oficial verifica su identidad **en persona** (INE) y, si está activado, con la huella 1:1 del Biométrico STC.
4. Otra persona con rol de aprobación autoriza y la AC emite `{numero}.cer`.
5. La persona descarga su `.cer` y lo lleva a SIFE, donde firma con `.cer` + `.key` + contraseña.

**No firma documentos.** Firmar es de SIFE-STC (`D:\FIRMA-ELECTRONICA`), que no se modifica para la primera versión.

## 2. Cómo se conecta con SIFE (contrato)

LLAVE METRO hace el papel de **AC externa**, el mismo que SIFE ya probó con `herramientas/ac_externa.py`
(ver `D:\FIRMA-ELECTRONICA\docs\SIMULACION-AC-EXTERNA.md`). Por eso SIFE no necesita código nuevo.

```
LLAVE METRO (:8500 / :5175)                               SIFE-STC (:8100)
 /pki/raiz.cer ─────────── se instala UNA vez ─────────►  SIFE_RAICES_EXTERNAS=<archivo raiz.cer>
 {numero}.cer + emisora.cer ── el titular los lleva ───►  Panel › Certificados › "LOCAL con AC externa"
 /pki/ocsp ◄────────────── antes de CADA firma ─────────  revocación en modo hard-fail
 /pki/crl/emisora.crl ◄─── respaldo de OCSP ────────────  y OCSP incrustado en el PDF (B-LT)
```

Requisitos que impone SIFE (no negociables):

| # | Requisito | Por qué |
|---|---|---|
| C1 | El `.cer` lleva AIA (OCSP) y CRL Distribution Points | SIFE valida la revocación en modo **hard-fail**: sin ellas, no firma |
| C2 | OCSP disponible siempre que alguien firme | Si LLAVE METRO está caído, **nadie con su certificado puede firmar** en SIFE |
| C3 | KeyUsage `digitalSignature` + `nonRepudiation` | SIFE exige `digital_signature` al importar |
| C4 | `.key` = PKCS#8 DER, PBES2 con PBKDF2-HMAC-SHA256 + AES-256-CBC | Es lo que abre `frontend/src/lib/firmaLocal.ts` de SIFE (WebCrypto no trae Argon2 ni 3DES) |
| C5 | Llave RSA 2048 (PKCS#1 v1.5, SHA-256) o EC P-256 | Lo que firma el navegador de SIFE |
| C6 | La URL de la AC queda grabada en los certificados | Se fija una vez (`LLAVE_URL_PUBLICA`); cambiarla deja huérfanos los emitidos |

**Cambio recomendado en SIFE (chico, después):** `importar_externo` no comprueba que el `.cer` sea del firmante al
que se asocia. Agregar que el `serialNumber`/`UID` del sujeto = `numero_empleado` del firmante.

## 3. Decisiones (2026-12-07, del usuario)

| # | Decisión |
|---|---|
| L1 | Proyecto aparte en `D:\LLAVE_METRO`, con su propia base |
| L2 | Desarrollo con **venv**, como SIFE. Sin Redis ni Celery: lo diferido va con tabla de salida + `manage.py`. Podman en Rocky Linux llega en la fase de producción |
| L3 | La llave y la CSR se generan **en el navegador**. El servidor nunca ve la llave ni su contraseña |
| L4 | El `.cer` llega a SIFE **a mano** (lo registra el oficial de SIFE). El aviso automático queda para después |
| L5 | Identidad: **presencial** con INE, huella 1:1 del Biométrico STC opcional (apagada por defecto). Sin OCR ni prueba de vida |

## 4. Política criptográfica (propuesta)

| Pieza | Valor | Nota |
|---|---|---|
| Llave del titular | RSA 2048, e = 65537 | La que conocen SAT y ADIP. EC P-256 configurable |
| Cifrado del `.key` | PBES2 · PBKDF2-HMAC-SHA256 · 600 000 iteraciones · AES-256-CBC | Interoperable con OpenSSL, `cryptography` y SIFE. **Argon2id no**: no existe en PKCS#8 estándar ni en WebCrypto |
| Contraseña del `.key` | ≥ 10 caracteres, se pide dos veces, distinta del usuario | Nunca viaja al servidor |
| Formato del certificado | `.cer` en DER (también PEM) | El prompt decía `.cert`: se usa `.cer`, como el SAT |
| AC raíz | RSA 4096, 20 años, **fuera de línea** (archivo cifrado, solo se usa para firmar la emisora y su CRL) | |
| AC emisora | RSA 3072, 10 años | En producción, en HSM (PKCS#11) |
| Certificado del titular | 2 años · KU digitalSignature + nonRepudiation · EKU emailProtection + documentSigning · OID de política propio | Sujeto: CN = nombre, serialNumber = CURP, UID = número de empleado |
| Revocación | OCSP firmado por la emisora + CRL cada 24 h | |

## 5. Modelo de datos simplificado

El prompt pide 20 tablas. Con las decisiones L1 a L5 alcanzan **9**:

| Tabla | Reemplaza (del prompt) |
|---|---|
| `Usuario` (UUID, roles en el mismo modelo) | users, user_profiles, roles, permissions |
| `Expediente` (máquina de estados) | identity_cases, identity_verifications |
| `EventoExpediente` | identity_case_events |
| `VerificacionIdentidad` (presencial / huella: quién, cuándo, resultado; **sin** guardar INE ni imágenes). En la fase 3 la validación presencial vive en `EventoExpediente.datos`; la tabla propia llega con la huella (fase 9) | identity_documents, biometric_verifications |
| `Consentimiento` (aviso de privacidad aceptado: versión y fecha) | biometric_consents |
| `SolicitudCertificado` (CSR) | certificate_requests |
| `Certificado` (serie, huella, estado, vigencia) | certificates, signing_credentials |
| `EventoCertificado` | certificate_events |
| `Bitacora` (encadenada por hash) | audit_logs, security_events |

Se quitan: `certificate_policies` y `certificate_authorities` (una sola política y una sola AC: van en configuración),
`notifications` (hasta tener SMTP) y `system_settings` (van en `.env`).

**Lo que NO se guarda nunca:** llaves privadas, contraseñas de `.key`, imágenes de la INE ni su folio completo, y
fotos o imágenes biométricas.

> **Cambio 2026-12-09 ([PLAN-EMISION-BIOMETRICA.md](PLAN-EMISION-BIOMETRICA.md)):** con la emisión presencial, LLAVE
> METRO **sí guarda plantillas biométricas** (no imágenes), cifradas en reposo con `LLAVE_LLAVES_CIFRADO`, en
> `biometria.Enrolamiento`. De la identificación guarda solo evidencia mínima: tipo, año de vigencia, últimos 4 del
> folio y, opcional, el SHA-256 del escaneo (calculado en el navegador; el escaneo no se sube). Sustituye a "plantillas
> biométricas: nunca" y a la huella 1:1 del Biométrico STC (L5), que se descarta.

Estados del expediente:

```
REGISTRADO → EN_REVISION → IDENTIDAD_VALIDADA → APROBADO → CERTIFICADO_EMITIDO → CERTIFICADO_REVOCADO
                 │                                   ▲
                 ├→ PENDIENTE_DE_CORRECCION ─────────┘ (vuelve a EN_REVISION)
                 └→ RECHAZADO
```

Regla de separación: quien **valida la identidad** no puede **aprobar la emisión** del mismo expediente (dos
personas), y nadie resuelve su propio expediente.

## 6. Roles

| Rol | Qué hace |
|---|---|
| `TITULAR` | Se registra, genera su llave, consulta su expediente, descarga su `.cer`, pide revocar |
| `VERIFICADOR` | Valida la identidad en persona (y huella si está activa) |
| `APROBADOR` | Autoriza la emisión, revoca |
| `ADMIN` | Usuarios y roles. No aprueba ni verifica |
| `AUDITOR` | Solo lectura de bitácora y expedientes |

Personal (todo menos TITULAR): contraseña + TOTP obligatorio.

Cómo quedó implementado (fase 2):

- **Usuario = número de empleado** (`username`), el mismo identificador que usa SIFE.
- La sesión del personal guarda `mfa` solo después del TOTP, y `TieneRol` lo exige para cualquier rol de personal: a
  un titular con sesión abierta al que le dan un rol, no le sirve hasta volver a entrar con su código.
- ADMIN no puede tener VERIFICADOR ni APROBADOR, y nadie cambia sus propios roles.
- Bloqueo de 15 minutos tras 5 fallos (contraseña o TOTP). El mismo mensaje si la cuenta no existe o la contraseña está
  mal. Un código TOTP aceptado no vuelve a servir.
- El login, el registro y el TOTP exigen CSRF aunque no haya sesión (contra el "login CSRF").
- **Recuperar acceso (hecho):** el ADMIN restablece la contraseña (temporal de 72 h que se ve UNA vez y se cambia al
  entrar; no va a la bitácora), restablece el TOTP del personal, desbloquea y desactiva/reactiva cuentas, nunca sobre
  sí mismo. Riesgo aceptado: un ADMIN que restablece contraseña Y TOTP de otra cuenta del personal podría entrar antes
  que el dueño: entrega en persona y bitácora. Con SMTP se podrá recuperar sin el ADMIN.
- **Riesgo aceptado:** alguien puede registrarse con el número de empleado de otra persona. No obtiene nada, porque el
  verificador revisa la INE en persona; la persona real lo reporta y el expediente se rechaza (fase 3).

## 7. Fases

Cada fase se entrega funcionando, con pruebas y validada por el usuario antes de pasar a la siguiente.

| Fase | Qué | Probás |
|---|---|---|
| **1 · Base** ✅ | Repo, Django + DRF, React + TS + Vite + Tailwind, `Usuario` con UUID (desde el día 1: cambiarlo después obliga a rehacer la base), `/api/salud/`, `.env.example` | `manage.py check`, `manage.py test`, abrir :5175 y ver "Backend OK" |
| **2 · Cuentas** ✅ | Registro del titular (con aviso de privacidad), login con sesión + CSRF, roles, TOTP para el personal, bloqueo tras fallos, cambio de contraseña, roles desde el panel, `crear_personal`, bitácora encadenada (adelantada de la fase 3) | Registro, login, rol sin permiso → 403 |
| **3 · Expediente** ✅ | Máquina de estados como tabla (`expedientes/servicio.py: REGLAS`), eventos de solo inserción, un expediente abierto por titular, datos congelados fuera de REGISTRADO/PENDIENTE_DE_CORRECCION, validación presencial (tipo de identificación + vigente + foto + datos, sin guardar el número), suplantación que libera número y CURP, bandeja del personal y "Mi trámite" | Transición prohibida → error; quien valida no aprueba; nadie resuelve el propio |
| **4 · AC de laboratorio** ✅ | Raíz RSA 4096 **fuera de línea** (su contraseña la pide la terminal; el servidor nunca la carga) + emisora RSA 3072 + respondedor OCSP. `/pki/{raiz,emisora}.{cer,pem}`, `/pki/crl/{raiz,emisora}.crl`, `/pki/ocsp` (POST y GET). Registro de emitidos en la base (`pki.Certificado`), una llave = un certificado. Comandos: `crear_ac`, `renovar_crl_raiz`, `exportar_raiz`, `revocar_certificado`, `emitir_laboratorio` (solo PRUEBAS) | **Probado con la lógica de SIFE** (pyhanko-certvalidator, hard-fail, OCSP por red): válido → revocado → SIFE lo rechaza |
| **5 · Llave en el navegador y emisión** ✅ | `lib/llave.ts`: WebCrypto genera RSA 2048, la cifra (PBES2 · PBKDF2-SHA256 · 600 000 · AES-256-CBC) y `@peculiar/x509` arma la CSR; antes de entregarla **reabre el `.key` y comprueba la pareja**. Orden: generar → descargar `.key` → mandar CSR (reautenticación con la contraseña de la cuenta) → emitir → `.cer` + `ac-emisora.cer` + `LEEME.txt` (sin contraseña). Vector fijo del navegador en `expedientes/tests_emision.py` | **OpenSSL, `cryptography` y el lector de SIFE abren el `.key`**; contraseña mala falla en los tres; la AC acepta la CSR |
| ~~6 · Verificación y emisión~~ | Absorbida: las bandejas llegaron en la fase 3 y la emisión en la 5 | — |
| **7 · Prueba con SIFE** ✅ | Guion completo con servidores reales: llave del navegador → trámite → SIFE registra y activa → oficio por API → **VÁLIDO B-LT** → revocar → **SIFE rechaza** → lo firmado antes sigue válido. Ver [INTEGRACION-SIFE.md](INTEGRACION-SIFE.md) | Hallazgos para SIFE: S1 (número de empleado desde `serialNumber`) y S2 (importar sin comprobar el titular) |
| **8 · Revocación y renovación** ✅ | El titular revoca el suyo ("perdí mi USB", reautenticación); el aprobador revoca desde la bandeja con motivo formal; **corregido**: antes revocar en la bandeja solo cerraba el expediente y el OCSP seguía diciendo "good". Renovación estilo SAT, sin cita: en los últimos `LLAVE_RENOVACION_DIAS` (30) días, se firma un reto con la llave VIGENTE y el navegador genera una llave NUEVA; todo o nada (si falla la emisión, el anterior sigue vigente). Vencido o revocado → trámite nuevo | Revocado → OCSP "revoked"; renovación con otra llave → 403; reto de un solo uso |
| 9 · Huella opcional | Conector al Biométrico STC (1:1), apagado por defecto | Con el simulador de SIFE (`biometrico_simulado.py`) |
| 10 · API de integración | `GET /api/v1/integracion/certificados/{serie}/{verificar,estado,cadena}` con HMAC | Nunca expone llaves (no las tiene) |
| 11 · Panel | Indicadores, búsqueda, historial | |
| 12 · Producción | Rocky Linux 9 + Podman + Nginx + TLS, SELinux enforcing, respaldos, AC emisora en HSM | |

### Riesgo aceptado en la fase 5: la CSR llega DESPUÉS de la aprobación

La identidad se valida en persona, pero la CSR la manda después la sesión del titular. Si alguien le roba la cuenta
entre la aprobación y la emisión, podría mandar SU CSR y obtener un certificado a nombre del titular.

Mitigación actual: la CSR exige volver a escribir la contraseña de la cuenta (con bloqueo tras 5 fallos), y el
titular lo nota porque su trámite pasa a CERTIFICADO_EMITIDO sin que él haya generado nada. Si en producción no
alcanza, hay dos opciones: **TOTP también para titulares**, o **CSR antes de la cita** (estilo SAT: el verificador
coteja en persona la huella de la CSR).

## 8. Lo que se quitó del prompt original y por qué

| Del prompt | Decisión | Por qué |
|---|---|---|
| OCR de INE y detección de documentos manipulados | Fuera | El verificador revisa en persona; el OCR no prueba autenticidad (el mismo prompt lo dice) |
| Prueba de vida y rostro | Fuera | No hay proveedor; rostro sin prueba de vida se suplanta con una foto |
| Redis + Celery | Fuera | No hay trabajo pesado; tabla de salida + comando, como los webhooks de SIFE |
| Generar la llave en el servidor | Fuera | La llave nace en el navegador (L3) |
| Argon2id + AES-GCM propio | Fuera | No es interoperable; PBES2 estándar (C4) |
| ZIP cifrado con `.cer` + `.key` | Fuera | La `.key` ya va cifrada; un ZIP cifrado solo agrega otra contraseña que olvidar |
| Verificación telefónica, notificaciones | Después | Hace falta SMTP / SMS institucional |

## 9. Pendientes de otras áreas

| # | Qué | Quién |
|---|---|---|
| I-1 | ¿El STC puede operar su propia AC con validez? Si no, LLAVE METRO queda como AC de pruebas o interna | Jurídico, Dirección, ADIP |
| I-3 | Aviso de privacidad para usar la huella al verificar identidad | Transparencia, Jurídico |
| I-4 | OID de política de certificación del STC | Jurídico / Informática |
