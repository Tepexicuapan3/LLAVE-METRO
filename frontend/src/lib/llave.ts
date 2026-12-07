/**
 * La llave del titular nace AQUÍ, en su navegador, con WebCrypto. Al servidor solo viaja la CSR (parte pública).
 *
 *   .key = PKCS#8 cifrado (RFC 5958 EncryptedPrivateKeyInfo) con PBES2 (RFC 8018):
 *          PBKDF2-HMAC-SHA256 · 600 000 iteraciones · sal de 16 bytes · AES-256-CBC · IV de 16 bytes. En DER.
 *          Es el formato que abren SIFE (firmaLocal.ts), OpenSSL y Python `cryptography`.
 *   .csr = PKCS#10 firmado con la llave nueva (prueba de posesión), armado con @peculiar/x509.
 *
 * Sin criptografía propia: WebCrypto genera, deriva, cifra y firma; aquí solo se arma el sobre DER.
 * La contraseña de la llave nunca sale de esta función.
 */
// @peculiar/x509 v3 usa tsyringe, que necesita este polyfill cargado ANTES que la librería
import 'reflect-metadata'
import { Pkcs10CertificateRequestGenerator } from '@peculiar/x509'
import { aEntero, entero, hijos, igual, leer, nulo, OID, octetos, oid, secuencia, valor } from './der.ts'

export const ITERACIONES = 600_000
const RSA = { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: Uint8Array.of(1, 0, 1), hash: 'SHA-256' }
const FIRMA = { name: 'RSASSA-PKCS1-v1_5' }

/** Reglas de la contraseña de la llave. Devuelve los problemas (vacío = válida). */
export function problemasContrasena(contrasena: string, repetida: string, numero: string): string[] {
  const p: string[] = []
  if (contrasena.length < 10) p.push('Al menos 10 caracteres')
  if (!/[A-Za-z]/.test(contrasena) || !/\d/.test(contrasena)) p.push('Combina letras y números')
  if (numero && contrasena.includes(numero)) p.push('No debe contener tu número de empleado')
  if (contrasena !== repetida) p.push('Las dos contraseñas no coinciden')
  return p
}

const buffer = (b: Uint8Array): ArrayBuffer => b.slice().buffer as ArrayBuffer

async function claveAes(contrasena: string, sal: Uint8Array, iteraciones: number, uso: KeyUsage): Promise<CryptoKey> {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(contrasena), 'PBKDF2', false,
    ['deriveKey'])
  return crypto.subtle.deriveKey({ name: 'PBKDF2', salt: buffer(sal), iterations: iteraciones, hash: 'SHA-256' },
    base, { name: 'AES-CBC', length: 256 }, false, [uso])
}

/** Cifra un PrivateKeyInfo (PKCS#8 en claro) y devuelve el EncryptedPrivateKeyInfo en DER. */
export async function cifrarPkcs8(pkcs8: Uint8Array, contrasena: string, iteraciones = ITERACIONES): Promise<Uint8Array> {
  const sal = crypto.getRandomValues(new Uint8Array(16))
  const iv = crypto.getRandomValues(new Uint8Array(16))
  const clave = await claveAes(contrasena, sal, iteraciones, 'encrypt')
  const cifrado = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-CBC', iv: buffer(iv) }, clave, buffer(pkcs8)))
  return secuencia(
    secuencia(
      oid(OID.pbes2),
      secuencia(
        // El PRF va EXPLÍCITO: si se omite, el estándar supone HMAC-SHA1 y SIFE lo rechaza
        secuencia(oid(OID.pbkdf2), secuencia(octetos(sal), entero(iteraciones), secuencia(oid(OID.hmacSha256), nulo()))),
        secuencia(oid(OID.aes256cbc), octetos(iv)),
      ),
    ),
    octetos(cifrado),
  )
}

/** Abre un .key (DER) con la contraseña, con la misma lectura que SIFE. Devuelve una llave NO exportable. */
export async function abrirLlave(der: Uint8Array, contrasena: string): Promise<CryptoKey> {
  const [algoritmo, datosCifrados] = hijos(der, leer(der, 0))
  const [oidEsquema, paramsEsquema] = hijos(der, algoritmo)
  if (!igual(valor(der, oidEsquema), OID.pbes2)) throw new Error('Cifrado de la llave no soportado (se espera PBES2)')
  const [kdf, cifrado] = hijos(der, paramsEsquema)
  const [oidKdf, paramsKdf] = hijos(der, kdf)
  if (!igual(valor(der, oidKdf), OID.pbkdf2)) throw new Error('Derivación no soportada (se espera PBKDF2)')
  const p = hijos(der, paramsKdf)
  const prf = p.find((n) => n.tag === 0x30)
  if (!prf || !igual(valor(der, hijos(der, prf)[0]), OID.hmacSha256)) throw new Error('Se espera PBKDF2 con SHA-256')
  const [oidCifrado, iv] = hijos(der, cifrado)
  if (!igual(valor(der, oidCifrado), OID.aes256cbc)) throw new Error('Se espera AES-256-CBC')

  const clave = await claveAes(contrasena, valor(der, p[0]), aEntero(valor(der, p[1])), 'decrypt')
  let pkcs8: Uint8Array
  try {
    pkcs8 = new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-CBC', iv: buffer(valor(der, iv)) }, clave,
      buffer(valor(der, datosCifrados))))
    const [, alg] = hijos(pkcs8, leer(pkcs8, 0))
    if (!igual(valor(pkcs8, hijos(pkcs8, alg)[0]), OID.rsaEncryption)) throw new Error()
  } catch {
    // Con una contraseña mala, AES-CBC puede "acertar" el relleno por azar y salir basura: se valida la estructura
    throw new Error('Contraseña incorrecta')
  }
  return crypto.subtle.importKey('pkcs8', buffer(pkcs8), { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false,
    ['sign'])
}

/**
 * Renovación: firma el reto del servidor con la llave ACTUAL (prueba de que la sigues teniendo).
 * Lo firmado = etiqueta + reto, igual que lo verifica el backend (expedientes/servicio.py: ETIQUETA_RETO).
 */
export async function firmarReto(llave: CryptoKey, etiqueta: string, reto: Uint8Array): Promise<Uint8Array> {
  const e = new TextEncoder().encode(etiqueta)
  const datos = new Uint8Array(e.length + reto.length)
  datos.set(e)
  datos.set(reto, e.length)
  return new Uint8Array(await crypto.subtle.sign(FIRMA, llave, buffer(datos)))
}

export type FirmaNueva = {
  /** El .key: llave privada cifrada con la contraseña del titular */
  llave: Uint8Array
  /** La CSR en PEM: lo ÚNICO que se envía al servidor */
  csrPem: string
}

/**
 * Genera la llave, la cifra, arma la CSR y COMPRUEBA que el .key abre con esa contraseña y hace pareja con la CSR
 * antes de devolverlo. Así nunca se entrega un archivo que después no abra.
 */
export async function generarFirma(contrasena: string, numeroEmpleado: string): Promise<FirmaNueva> {
  const par = (await crypto.subtle.generateKey(RSA, true, ['sign', 'verify'])) as CryptoKeyPair
  const pkcs8 = new Uint8Array(await crypto.subtle.exportKey('pkcs8', par.privateKey))
  const llave = await cifrarPkcs8(pkcs8, contrasena)
  pkcs8.fill(0) // la copia en claro deja de servir en cuanto se cifra
  // El sujeto de la CSR es solo informativo: LLAVE METRO pone la identidad con los datos del expediente
  const csr = await Pkcs10CertificateRequestGenerator.create(
    { name: `CN=${numeroEmpleado.replace(/[,+="<>#;\\]/g, '')}`, keys: par, signingAlgorithm: FIRMA }, crypto)

  const reabierta = await abrirLlave(llave, contrasena)
  const prueba = crypto.getRandomValues(new Uint8Array(32))
  const firma = await crypto.subtle.sign(FIRMA, reabierta, buffer(prueba))
  if (!(await crypto.subtle.verify(FIRMA, par.publicKey, firma, buffer(prueba)))) {
    throw new Error('La llave generada no pasó la comprobación. Vuelve a intentarlo')
  }
  return { llave, csrPem: csr.toString('pem') }
}
