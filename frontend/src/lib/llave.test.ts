/**
 * Pruebas de la llave del navegador con el WebCrypto de Node (el mismo estándar que el navegador).
 *   pnpm test
 * Con LLAVE_VECTOR=<carpeta> además escribe prueba.key / prueba.csr para comprobar con OpenSSL y Python.
 */
import 'reflect-metadata'
import assert from 'node:assert/strict'
import { writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { Pkcs10CertificateRequest } from '@peculiar/x509'
import { entero, hex } from './der.ts'
import { abrirLlave, cifrarPkcs8, firmarReto, generarFirma, problemasContrasena } from './llave.ts'

const CONTRASENA = 'Llave-de-prueba-2026'

test('genera .key que abre con su contraseña y CSR que hace pareja', async () => {
  const { llave, csrPem } = await generarFirma(CONTRASENA, '10002')
  const csr = new Pkcs10CertificateRequest(csrPem)
  assert.ok(await csr.verify(), 'la CSR debe estar firmada con la llave nueva')
  assert.equal(csr.subject, 'CN=10002')
  const privada = await abrirLlave(llave, CONTRASENA)
  assert.equal(privada.extractable, false)
  const datos = new TextEncoder().encode('documento')
  const firma = await crypto.subtle.sign({ name: 'RSASSA-PKCS1-v1_5' }, privada, datos)
  const publica = await csr.publicKey.export(crypto)
  assert.ok(await crypto.subtle.verify({ name: 'RSASSA-PKCS1-v1_5' }, publica, firma, datos))

  if (process.env.LLAVE_VECTOR) {
    writeFileSync(join(process.env.LLAVE_VECTOR, 'prueba.key'), llave)
    writeFileSync(join(process.env.LLAVE_VECTOR, 'prueba.csr'), csrPem)
  }
})

test('contraseña equivocada no abre', async () => {
  const { llave } = await generarFirma(CONTRASENA, '10002')
  await assert.rejects(abrirLlave(llave, 'otra-contrasena-1'), /Contraseña incorrecta/)
})

test('parámetros del cifrado: PBES2, PBKDF2-SHA256 con 600 000 iteraciones, AES-256-CBC', async () => {
  const { llave } = await generarFirma(CONTRASENA, '10002')
  const h = hex(llave)
  assert.ok(h.includes('2a864886f70d01050d'), 'PBES2')
  assert.ok(h.includes('2a864886f70d01050c'), 'PBKDF2')
  assert.ok(h.includes('2a864886f70d0209'), 'PRF HMAC-SHA256 explícito')
  assert.ok(h.includes('60864801650304012a'), 'AES-256-CBC')
  assert.ok(h.includes(hex(entero(600_000))), '600 000 iteraciones')
})

test('dos llaves nunca salen iguales (sal e IV al azar)', async () => {
  const pkcs8 = crypto.getRandomValues(new Uint8Array(64))
  const a = await cifrarPkcs8(pkcs8, CONTRASENA, 1000)
  const b = await cifrarPkcs8(pkcs8, CONTRASENA, 1000)
  assert.notEqual(hex(a), hex(b))
})

test('reglas de la contraseña de la llave', () => {
  assert.deepEqual(problemasContrasena('Abcdefgh12', 'Abcdefgh12', '10002'), [])
  assert.ok(problemasContrasena('corta1', 'corta1', '10002').length > 0)
  assert.ok(problemasContrasena('soloLetrasLargas', 'soloLetrasLargas', '10002').length > 0)
  assert.ok(problemasContrasena('Mi10002numero', 'Mi10002numero', '10002').length > 0)
  assert.ok(problemasContrasena('Abcdefgh12', 'Abcdefgh13', '10002').length > 0)
})

test('firma del reto de renovación: etiqueta + reto, verificable con la llave pública', async () => {
  const { llave, csrPem } = await generarFirma(CONTRASENA, '10002')
  const privada = await abrirLlave(llave, CONTRASENA)
  const reto = crypto.getRandomValues(new Uint8Array(32))
  const firma = await firmarReto(privada, 'LLAVE-METRO|renovacion|v1|', reto)
  const esperado = new Uint8Array([...new TextEncoder().encode('LLAVE-METRO|renovacion|v1|'), ...reto])
  const publica = await new Pkcs10CertificateRequest(csrPem).publicKey.export(crypto)
  assert.ok(await crypto.subtle.verify({ name: 'RSASSA-PKCS1-v1_5' }, publica, firma, esperado))
})

test('entero DER', () => {
  assert.equal(hex(entero(600_000)), '0203' + '0927c0')
  assert.equal(hex(entero(128)), '02020080') // con el bit alto se antepone un 0
  assert.equal(hex(entero(0)), '020100')
})
