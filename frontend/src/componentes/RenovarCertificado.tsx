import { useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { certificados, type Certificado } from '../api/certificados'
import { guardar } from '../lib/descargas'
import { abrirLlave, firmarReto, generarFirma, problemasContrasena, type FirmaNueva } from '../lib/llave'
import { ArchivosFirma } from './ArchivosFirma'
import { Aviso, Boton, Campo } from './ui'

const aB64 = (b: Uint8Array) => btoa(String.fromCharCode(...b))
const deB64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0))

/**
 * Renovación estilo SAT, sin cita: con tu llave ACTUAL (prueba de que la sigues teniendo) pides un certificado para
 * una llave NUEVA que genera tu navegador. El certificado anterior queda revocado como "reemplazado".
 */
export function RenovarCertificado({ numero, alTerminar, alCancelar }: {
  numero: string
  alTerminar: () => void
  alCancelar: () => void
}) {
  const [archivo, setArchivo] = useState<File | null>(null)
  const [actual, setActual] = useState('')
  const [nueva, setNueva] = useState('')
  const [repetida, setRepetida] = useState('')
  const [estado, setEstado] = useState('')
  const [error, setError] = useState('')
  const [listo, setListo] = useState<{ firma: FirmaNueva; cert: Certificado } | null>(null)
  const problemas = problemasContrasena(nueva, repetida, numero)

  async function renovar(ev: FormEvent) {
    ev.preventDefault()
    if (!archivo || problemas.length) return
    setError('')
    try {
      setEstado('Abriendo tu llave actual en este navegador…')
      const llaveActual = await abrirLlave(new Uint8Array(await archivo.arrayBuffer()), actual)
      setActual('')
      const { reto, etiqueta } = await certificados.retoRenovacion()
      const firmaReto = await firmarReto(llaveActual, etiqueta, deB64(reto))
      setEstado('Generando tu llave nueva en este equipo…')
      const firma = await generarFirma(nueva, numero)
      setNueva('')
      setRepetida('')
      // Primero la llave nueva al disco; después el certificado (nunca un certificado sin su llave)
      guardar(`${numero}.key`, firma.llave, 'application/pkcs8')
      setEstado('Emitiendo tu certificado nuevo…')
      const cert = await certificados.renovar(aB64(firmaReto), firma.csrPem)
      setListo({ firma, cert })
      setEstado('')
    } catch (e) {
      setEstado('')
      setError(e instanceof ErrorApi || e instanceof Error ? e.message : 'No se pudo renovar')
    }
  }

  if (listo) {
    return (
      <div className="mt-3">
        <ArchivosFirma numero={numero} llave={listo.firma.llave} cert={listo.cert}
          titulo="¡Renovado! Tu certificado anterior quedó reemplazado: usa los archivos nuevos." />
        <Boton className="mt-4" onClick={alTerminar}>Ya guardé mis archivos nuevos</Boton>
      </div>
    )
  }

  return (
    <form onSubmit={renovar} className="mt-3 rounded-control border border-riel p-3">
      <h4 className="mb-2 font-medium">Renovar mi certificado</h4>
      {error && <Aviso>{error}</Aviso>}
      {estado && <Aviso tipo="info">{estado}</Aviso>}
      <p className="mb-3 text-sm text-tinta-2">
        Primero confirma que tienes tu llave actual. Después tu navegador genera una llave nueva.
      </p>
      <label className="mb-1 block text-sm font-medium text-tinta-2">Tu llave ACTUAL ({numero}.key)</label>
      <input type="file" accept=".key" onChange={(e) => setArchivo(e.target.files?.[0] ?? null)} className="mb-3 text-sm" />
      <Campo etiqueta="Contraseña de tu llave actual" name="actual" type="password" required value={actual}
        onChange={(e) => setActual(e.target.value)} autoComplete="off" />
      <Campo etiqueta="Contraseña para la llave NUEVA" name="nueva" type="password" required value={nueva}
        onChange={(e) => setNueva(e.target.value)} autoComplete="new-password" />
      <Campo etiqueta="Repítela" name="repetida" type="password" required value={repetida}
        onChange={(e) => setRepetida(e.target.value)} autoComplete="new-password" />
      {nueva && (
        <ul className="mb-3 text-xs">
          {problemas.length === 0
            ? <li className="text-ok">✔ La contraseña nueva cumple las reglas</li>
            : problemas.map((p) => <li key={p} className="text-alerta">• {p}</li>)}
        </ul>
      )}
      <div className="flex gap-2">
        <Boton disabled={!archivo || !actual || problemas.length > 0 || !!estado}>Renovar</Boton>
        <button type="button" onClick={alCancelar} className="w-full rounded-control border border-riel bg-placa py-2.5 text-sm font-semibold hover:border-tinta-2">
          Cancelar
        </button>
      </div>
    </form>
  )
}
