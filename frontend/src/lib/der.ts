/**
 * DER mínimo: solo lo necesario para escribir y leer un PKCS#8 cifrado (EncryptedPrivateKeyInfo con PBES2).
 * No es criptografía: es el "sobre" donde van los parámetros que luego usa WebCrypto.
 * El lector es el mismo de SIFE (frontend/src/lib/firmaLocal.ts): si LLAVE METRO puede reabrir su .key con él,
 * SIFE también.
 */

// ------------------------------------------------------------------ escritor

function largo(n: number): Uint8Array {
  if (n < 0x80) return Uint8Array.of(n)
  const bytes: number[] = []
  for (let x = n; x > 0; x = Math.floor(x / 256)) bytes.unshift(x & 0xff)
  return Uint8Array.of(0x80 | bytes.length, ...bytes)
}

export function unir(...partes: Uint8Array[]): Uint8Array {
  const total = partes.reduce((s, p) => s + p.length, 0)
  const r = new Uint8Array(total)
  let pos = 0
  for (const p of partes) {
    r.set(p, pos)
    pos += p.length
  }
  return r
}

function tlv(tag: number, valor: Uint8Array): Uint8Array {
  return unir(Uint8Array.of(tag), largo(valor.length), valor)
}

export const secuencia = (...hijos: Uint8Array[]) => tlv(0x30, unir(...hijos))
export const octetos = (b: Uint8Array) => tlv(0x04, b)
export const nulo = () => Uint8Array.of(0x05, 0x00)

export function oid(hex: string): Uint8Array {
  return tlv(0x06, Uint8Array.from(hex.match(/../g)!.map((h) => parseInt(h, 16))))
}

/** INTEGER positivo (iteraciones de PBKDF2). */
export function entero(n: number): Uint8Array {
  if (!Number.isSafeInteger(n) || n < 0) throw new Error('Entero fuera de rango')
  const bytes: number[] = []
  for (let x = n; x > 0; x = Math.floor(x / 256)) bytes.unshift(x & 0xff)
  if (bytes.length === 0 || bytes[0] & 0x80) bytes.unshift(0)
  return tlv(0x02, Uint8Array.from(bytes))
}

// ------------------------------------------------------------------ lector (copiado de SIFE)

export interface Nodo {
  tag: number
  inicio: number // donde empieza el valor
  fin: number
}

export function leer(b: Uint8Array, pos: number): Nodo {
  const tag = b[pos]
  let largoValor = b[pos + 1]
  let inicio = pos + 2
  if (largoValor & 0x80) {
    const n = largoValor & 0x7f
    if (n === 0 || n > 4) throw new Error('Estructura ASN.1 no soportada')
    largoValor = 0
    for (let i = 0; i < n; i++) largoValor = (largoValor << 8) | b[inicio + i]
    inicio += n
  }
  if (inicio + largoValor > b.length) throw new Error('Archivo de llave truncado o dañado')
  return { tag, inicio, fin: inicio + largoValor }
}

export function hijos(b: Uint8Array, n: Nodo): Nodo[] {
  const r: Nodo[] = []
  for (let p = n.inicio; p < n.fin; ) {
    const h = leer(b, p)
    r.push(h)
    p = h.fin
  }
  return r
}

export const valor = (b: Uint8Array, n: Nodo) => b.subarray(n.inicio, n.fin)
export const hex = (a: Uint8Array) => Array.from(a, (x) => x.toString(16).padStart(2, '0')).join('')
export const igual = (a: Uint8Array, h: string) => hex(a) === h

export function aEntero(bytes: Uint8Array): number {
  let n = 0
  for (const x of bytes) n = n * 256 + x
  return n
}

export const OID = {
  pbes2: '2a864886f70d01050d', // 1.2.840.113549.1.5.13
  pbkdf2: '2a864886f70d01050c', // 1.2.840.113549.1.5.12
  hmacSha256: '2a864886f70d0209', // 1.2.840.113549.2.9
  aes256cbc: '60864801650304012a', // 2.16.840.1.101.3.4.1.42
  rsaEncryption: '2a864886f70d010101', // 1.2.840.113549.1.1.1
}
