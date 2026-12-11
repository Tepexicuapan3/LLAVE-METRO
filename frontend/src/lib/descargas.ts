/** Guarda un archivo con la descarga normal del navegador (el usuario elige carpeta o memoria USB). */
export function guardar(nombre: string, contenido: Uint8Array | string, tipo: string) {
  const datos = typeof contenido === 'string' ? contenido : contenido.slice()
  const url = URL.createObjectURL(new Blob([datos], { type: tipo }))
  const a = document.createElement('a')
  a.href = url
  a.download = nombre
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

type VentanaConSelector = Window & {
  showSaveFilePicker?: (o: { suggestedName: string; types?: { description: string; accept: Record<string, string[]> }[] })
    => Promise<{ createWritable: () => Promise<{ write: (d: Blob) => Promise<void>; close: () => Promise<void> }> }>
}

/**
 * Ventanilla: pide DÓNDE guardar (la memoria USB) con el selector de Edge/Chrome. Sin selector (otro navegador),
 * cae a la descarga normal. Devuelve false si la persona canceló el selector.
 */
export async function guardarEnUsb(nombre: string, contenido: Uint8Array | string, tipo: string): Promise<boolean> {
  const w = window as VentanaConSelector
  if (!w.showSaveFilePicker) {
    guardar(nombre, contenido, tipo)
    return true
  }
  const extension = nombre.slice(nombre.lastIndexOf('.'))
  try {
    const archivo = await w.showSaveFilePicker({
      suggestedName: nombre,
      types: [{ description: nombre, accept: { [tipo.split(';')[0]]: [extension] } }],
    })
    const escritor = await archivo.createWritable()
    await escritor.write(new Blob([typeof contenido === 'string' ? contenido : contenido.slice()], { type: tipo }))
    await escritor.close()
    return true
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') return false
    throw e
  }
}

/** SHA-256 en hexadecimal de un archivo, calculado aquí: el archivo no sale del navegador. */
export async function sha256Hex(archivo: Blob): Promise<string> {
  const digesto = await crypto.subtle.digest('SHA-256', await archivo.arrayBuffer())
  return [...new Uint8Array(digesto)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

/** Instrucciones que acompañan a los archivos. NUNCA lleva la contraseña. */
export function leeme(numero: string, serie: string, vigenteHasta: string): string {
  return `LLAVE METRO - Tu firma electrónica (ENTORNO DE PRUEBAS: sin validez jurídica)
=================================================================================

Archivos
--------
  ${numero}.key        Tu LLAVE PRIVADA, cifrada con la contraseña que elegiste.
                       Formato: PKCS#8 DER, PBES2 (PBKDF2-HMAC-SHA256, 600 000 iteraciones, AES-256-CBC),
                       RSA 2048. NO la compartas con nadie, ni con el personal de LLAVE METRO.
  ${numero}.cer        Tu CERTIFICADO (público). X.509 en DER.
                       Serie: ${serie}
                       Vigente hasta: ${vigenteHasta}
  ac-emisora.cer       Certificado de la autoridad que emitió el tuyo (cadena de confianza).

Cómo guardarlos
---------------
  - Copia los tres archivos a una memoria USB y a un segundo lugar seguro bajo tu control.
    Sugerencia de carpetas:
        MI_FIRMA_DIGITAL/certificado/${numero}.cer
        MI_FIRMA_DIGITAL/certificado/ac-emisora.cer
        MI_FIRMA_DIGITAL/llave_privada/${numero}.key
  - La contraseña de la llave NO está en este archivo ni en ningún servidor. Si la olvidas o pierdes
    el .key, NADIE puede recuperarlos: hay que revocar el certificado y tramitar uno nuevo.

Cómo firmar
-----------
  En SIFE (firma electrónica del STC), cuando te pida tu firma LOCAL, elige ${numero}.cer y ${numero}.key
  y escribe la contraseña de la llave. La llave se abre en tu navegador: no se envía a ningún servidor.

Si pierdes la memoria USB o crees que alguien conoce tu contraseña
------------------------------------------------------------------
  Pide la revocación de inmediato en LLAVE METRO o con el personal de certificados.
  Lo que firmaste ANTES de la revocación sigue siendo válido.
`
}
