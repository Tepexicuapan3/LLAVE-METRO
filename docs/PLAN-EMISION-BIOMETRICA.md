# Plan · Emisión presencial con biometría (LLAVE METRO) y firma con .cer + .key + contraseña (SIFE)

> **Entorno de PRUEBAS.** Biometría simulada, certificados sin validez jurídica.
> Estado: **Fases 1 y 2 IMPLEMENTADAS** (2026-12-09), biometría con simulador. Siguiente: prueba completa con el
> expediente 40488 (docs/PRUEBA-COMPLETA.md) y corregir lo que aparezca.

## 1. La idea y la regla que NO se rompe

**La biometría NO genera la llave: autoriza a generarla.** La huella, el iris y el rostro prueban *quién está
frente a la ventanilla*; la llave privada sigue naciendo **al azar** (WebCrypto, en el navegador) y queda
protegida con una **contraseña que solo conoce el titular**.

¿Por qué no derivar la llave de la huella?

| Problema | Consecuencia si fuera la llave |
|---|---|
| No es secreta (la dejas en cada vaso) | Quien copie tu huella tiene tu llave |
| No se puede revocar | Si se compromete, no puedes "sacar una huella nueva" |
| Nunca se lee igual dos veces | No sirve como semilla criptográfica estable |

### Enrolar y comparar en momentos DISTINTOS

Comparar una huella contra la que se tomó hace 10 segundos no prueba nada. Por eso:

| Momento | Quién | Qué pasa con la biometría |
|---|---|---|
| **Validar identidad** (presencial, con INE) | Verificador | **ENROLAMIENTO**: se capturan huella/iris/rostro y se ligan a la persona que mostró su INE |
| **Ventanilla de emisión** | Oficial de emisión (≠ verificador) | **COMPARACIÓN 1:1**: solo si coincide se genera la llave |
| Reposición (USB perdida), renovación, revocación presencial | Oficial | **COMPARACIÓN 1:1** contra el mismo enrolamiento |

### Flujo objetivo

```
LLAVE METRO                                                               SIFE
 1. Titular se registra (portal)
 2. Verificador: INE + ENROLA huella/iris/rostro       ─► IDENTIDAD_VALIDADA
 3. Aprobador aprueba                                  ─► APROBADO
 4. VENTANILLA (PC del oficial + lector + USB):
      a. Comparación 1:1 en LLAVE ── COINCIDE ──┐
      b. El TITULAR teclea su contraseña ×2     │  (el oficial no la ve)
      c. Su navegador genera la llave ◄─────────┘
      d. 40488.key ──► USB (PKCS#8 cifrado con su contraseña)
      e. CSR ──► AC de LLAVE ──► 40488.cer + ac-emisora.cer ──► USB    ─► EMITIDO
                                                                           5. Sube 40488.cer una vez (se valida solo)
                                                                           6. Cada firma: .key + contraseña
                                                                              OCSP de LLAVE ─► PAdES B-LT
```

## 2. Decisiones (2026-12-09)

| # | Decisión | Elegido | Consecuencia |
|---|---|---|---|
| D1 | Contraseña de la `.key` | **La teclea el titular** en la ventanilla | Nunca viaja al backend; el oficial no la ve |
| D2 | Dónde viven las plantillas | **En LLAVE METRO.** Se descarta depender del Biométrico STC | LLAVE necesita su propio enrolamiento, comparador y custodia de datos sensibles (ver riesgos) |
| D3 | Lectores | **Ninguno aún: simulador** | Todo detrás de una interfaz de drivers; el driver real se agrega cuando haya modelo |
| D4 | Modalidades | Huella e iris autorizan; **rostro solo apoyo** con el oficial presente | Sin prueba de vida, una foto engaña a un comparador facial |
| D5 | SIFE conoce el `.cer` | **El titular lo sube una vez**; SIFE valida cadena + OCSP + número y lo da de alta sin oficial | Se quita un paso manual |
| D6 | SIFE pide la `.key` | **En cada firma**, con contraseña | `SIFE_LLAVE_ABIERTA_SEGUNDOS=0` por defecto |
| D7 | Documentos oficiales | **Solo evidencia, sin imágenes**: tipo, año de vigencia, últimos 4 del folio y SHA-256 opcional del escaneo (calculado en el navegador; el escaneo no se sube) | Si roban la base no hay copias de INE para suplantar. Si LLAVE opera como AC formal y la ley exige conservar copias, se pasa a copias cifradas con caducidad (plazo lo fija Jurídico) |

### Riesgos de D2 (asumidos, a mitigar)

| Riesgo | Mitigación |
|---|---|
| LLAVE pasa a custodiar **datos personales sensibles** | Guardar **plantillas**, nunca imágenes; cifradas en reposo con `LLAVE_LLAVES_CIFRADO` (ya existe `config/cifrado.py`); aviso de privacidad específico |
| Hay que construir el comparador | Interfaz `Comparador` con drivers: `simulado` (PRUEBAS) → huella SourceAFIS → iris. El matcher SourceAFIS del Biométrico puede tomarse como **referencia de código**, sin depender del servicio |
| Calibración (falsos aceptados/rechazados) | Umbrales por modalidad en settings; medir FAR/FRR antes de datos reales |

**Legal (bloqueante para datos reales, no para PRUEBAS):** aviso de privacidad y consentimiento expreso para
biometría con finalidad "emisión de firma electrónica"; visto bueno de Transparencia y Jurídico.

## 3. Fases

### Fase 0 · Prueba con tu expediente, con lo que YA existe (sin código)

| Paso | Quién | Estado |
|---|---|---|
| `datos_demo` (90001 ADMIN, 90002 VERIFICADOR, 90003 APROBADOR, 90005 AUDITOR) | Claude | ✅ |
| `crear_ac` | Titular (pide contraseña de la raíz) | ⏳ |
| `exportar_raiz` → `D:\secretos-dev\raices\llave-metro-raiz.cer` | Claude | ⏳ |
| 90002 valida identidad, 90003 aprueba el expediente 40488 | Titular en el portal | ⏳ |
| "Generar mi firma" → `40488.key`, `40488.cer`, `ac-emisora.cer` a la USB | Titular | ⏳ |
| SIFE: `SIFE_RAICES_EXTERNAS`, registrar `.cer`, activar, firmar, `/validar` → **VÁLIDO B-LT** | Titular | ⏳ |

### Fase 1 · LLAVE METRO: biometría propia + ventanilla de emisión ✅

Implementado: `backend/apps/biometria/` (modelos, `comparador.py` con driver `simulado`, `servicio.py`, vistas y
14 pruebas), `expedientes/servicio.py` (`_revisar_validacion` con evidencia + biometría, `emitir_en_ventanilla`,
autoservicio cerrado), rol `OFICIAL_EMISION` (90004 en `datos_demo`), portal: panel "Biometría" en la bandeja,
campos de evidencia al validar, página `/ventanilla`. `LLAVE_EMISION_PRESENCIAL=0` regresa al flujo anterior.

**1.1 Backend · app `biometria`**
- `Enrolamiento` (titular, modalidad, posición del dedo/ojo, plantilla **cifrada**, calidad, proveedor, verificador,
  momento). Solo comparan plantillas del mismo `proveedor`.
- `Comparador` (interfaz) + driver `simulado`: la "muestra" es un token; coincide si es el del titular (mismo truco
  que `FIRMA-ELECTRONICA/herramientas/biometrico_simulado.py`). `LLAVE_BIOMETRIA_DRIVER=simulado` solo en PRUEBAS.
- `ComprobacionBiometrica` de **un solo uso**: id, titular, modalidad, resultado, puntaje, oficial, estación,
  vence en 5 min, `usada`. Máximo 3 intentos por comprobación.
- Bitácora: enrolar, comparar (COINCIDE / NO_COINCIDE), sin imagen ni plantilla.

**1.2 Backend · expedientes y certificados**
- "Validar identidad" exige al menos un enrolamiento de huella o iris.
- Rol nuevo `OFICIAL_EMISION`; quien verificó o aprobó ese expediente **no** puede emitirlo (separación de funciones).
- `POST /certificados/solicitar` desde ventanilla exige una `ComprobacionBiometrica` COINCIDE, vigente, sin usar y
  del mismo titular; la consume **antes** de emitir. Se quita la emisión de autoservicio desde casa.

**1.3 Frontend**
- Verificador: paso "Enrolar biometría" dentro de Validar identidad (captura simulada en PRUEBAS).
- Pantalla **Ventanilla** (OFICIAL_EMISION): buscar expediente APROBADO → comparar → pantalla del titular para la
  contraseña → `generarFirma()` (ya existe en `src/lib/llave.ts`) → guardar en la USB con `showSaveFilePicker`
  (Edge/Chrome) → CSR + id de comprobación → `.cer`, `ac-emisora.cer`, `LEEME.txt` → comprobante imprimible
  (número, serie, huella SHA-256, fecha, oficial; **sin** contraseña).

**1.4 Pruebas**
- Sin comprobación, de otro titular, reusada, vencida o NO_COINCIDE → 403, nada emitido.
- Rostro solo → no autoriza.
- El verificador/aprobador del expediente no puede emitirlo.
- La contraseña no aparece en ningún payload al backend.
- La plantilla en la base está cifrada (no es legible sin `LLAVE_LLAVES_CIFRADO`).

### Fase 2 · SIFE: firmar con .key + contraseña en cada firma ✅

Implementado en `D:\FIRMA-ELECTRONICA`: `certificados/servicios.py` (`reto_registro`, `registrar_propio`: reto de un
solo uso en la caché porque la API usa JWT; número desde UID o serialNumber como el validador PAdES; posesión antes
de la red; da de baja el certificado externo anterior SOLO si su AC ya lo revocó), rutas
`/api/portal/certificado/externo/reto/` y `/api/portal/certificado/externo/`, `SIFE_AUTOREGISTRO_EXTERNO` (1) y
`SIFE_LLAVE_ABIERTA_MINUTOS` (0, va en el perfil). Portal: panel "Registrar mi certificado" en Mi firma; el diálogo
de firma no ofrece mantener la llave abierta con 0. 9 pruebas con la AC externa simulada por HTTP (OCSP real).

- "Mi firma": el titular sube `40488.cer` (+ `ac-emisora.cer`) y su `.key` (prueba de posesión, ya existe). SIFE
  valida cadena contra `SIFE_RAICES_EXTERNAS`, OCSP en LLAVE y número = firmante, y lo da de alta sin oficial
  (reusar `backend/apps/certificados/servicios.py:181`).
- `SIFE_LLAVE_ABIERTA_SEGUNDOS` (default 0): pedir `.key` y contraseña en cada firma.
- Pruebas: otra AC, otro número, revocado en LLAVE, LLAVE apagado → no firma.

### Fase 3 · Antes de datos reales

- Aviso de privacidad y consentimiento biométrico (bloqueante).
- Driver real de huella (cuando haya lector) y de iris; calibrar umbrales con FAR/FRR.
- Prueba de vida si se quiere que el rostro autorice.
- Reporte de emisiones por oficial para el AUDITOR.

## 4. Qué NO cambia

- La llave privada nunca toca un servidor.
- La raíz de la AC sigue fuera de línea (`crear_ac` por terminal).
- SIFE confía en LLAVE solo por su raíz y su OCSP: una revocación en LLAVE bloquea la siguiente firma.
