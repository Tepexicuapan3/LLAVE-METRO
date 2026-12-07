import { useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { certificados, type Certificado } from '../api/certificados'
import { guardar, leeme } from '../lib/descargas'
import { generarFirma, problemasContrasena, type FirmaNueva } from '../lib/llave'
import { Aviso, Boton, Campo } from './ui'

type Paso =
  | { tipo: 'datos' }
  | { tipo: 'generando' }
  | { tipo: 'enviar'; firma: FirmaNueva } // .key ya descargado; falta mandar la CSR
  | { tipo: 'lista'; firma: FirmaNueva; cert: Certificado }

/**
 * Orden deliberado: 1) generar y comprobar la llave, 2) DESCARGAR el .key, 3) mandar la CSR.
 * Si la emisión falla queda un .key huérfano que no sirve para nada; al revés, quedaría un certificado sin llave.
 */
export function GenerarFirma({ numero, alEmitir }: { numero: string; alEmitir: () => void }) {
  const [paso, setPaso] = useState<Paso>({ tipo: 'datos' })
  const [contrasena, setContrasena] = useState('')
  const [repetida, setRepetida] = useState('')
  const [cuenta, setCuenta] = useState('')
  const [entiendo, setEntiendo] = useState(false)
  const [error, setError] = useState('')
  const problemas = problemasContrasena(contrasena, repetida, numero)

  async function enviar(firma: FirmaNueva) {
    setError('')
    try {
      const cert = await certificados.solicitar(firma.csrPem, cuenta)
      setCuenta('')
      setPaso({ tipo: 'lista', firma, cert })
    } catch (e) {
      setPaso({ tipo: 'enviar', firma })
      setError(e instanceof ErrorApi ? e.message : 'No se pudo emitir el certificado')
    }
  }

  async function generar(ev: FormEvent) {
    ev.preventDefault()
    if (problemas.length || !entiendo || !cuenta) return
    setError('')
    setPaso({ tipo: 'generando' })
    try {
      const firma = await generarFirma(contrasena, numero)
      setContrasena('')
      setRepetida('')
      guardar(`${numero}.key`, firma.llave, 'application/pkcs8')
      await enviar(firma)
    } catch (e) {
      setPaso({ tipo: 'datos' })
      setError(e instanceof Error ? e.message : 'No se pudo generar la llave')
    }
  }

  if (paso.tipo === 'generando') {
    return <Aviso tipo="info">Generando tu llave en este equipo… No cierres la página.</Aviso>
  }

  if (paso.tipo === 'enviar') {
    return (
      <form onSubmit={(e) => { e.preventDefault(); void enviar(paso.firma) }}>
        {error && <Aviso>{error}</Aviso>}
        <Aviso tipo="info">
          Tu llave ya se descargó ({numero}.key), pero falta emitir el certificado. Corrige y vuelve a intentar: no
          hace falta generar otra llave.
        </Aviso>
        <Campo etiqueta="Contraseña de tu CUENTA" name="cuenta" type="password" required value={cuenta}
          onChange={(e) => setCuenta(e.target.value)} autoComplete="current-password" />
        <div className="flex gap-2">
          <Boton>Reintentar</Boton>
          <button type="button" onClick={() => guardar(`${numero}.key`, paso.firma.llave, 'application/pkcs8')}
            className="w-full rounded-md border border-slate-300 text-sm">Descargar el .key otra vez</button>
        </div>
      </form>
    )
  }

  if (paso.tipo === 'lista') {
    const { cert, firma } = paso
    const vence = new Date(cert.vigente_hasta).toLocaleDateString('es-MX')
    return (
      <div>
        <Aviso tipo="ok">¡Listo! Tu certificado fue emitido. Guarda los cuatro archivos en tu memoria USB.</Aviso>
        <dl className="mb-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-slate-500">Serie</dt><dd className="break-all font-mono text-xs">{cert.serie}</dd>
          <dt className="text-slate-500">Vigente hasta</dt><dd>{vence}</dd>
          <dt className="text-slate-500">Huella</dt><dd className="break-all font-mono text-xs">{cert.huella_sha256}</dd>
        </dl>
        <div className="grid gap-2 sm:grid-cols-2">
          <button onClick={() => guardar(`${numero}.key`, firma.llave, 'application/pkcs8')}
            className="rounded-md border border-slate-300 px-3 py-2 text-sm">1 · {numero}.key (llave privada)</button>
          <a href={certificados.urlCer(cert.id)} download
            className="rounded-md border border-slate-300 px-3 py-2 text-center text-sm">2 · {numero}.cer (certificado)</a>
          <a href={certificados.urlCadena} download="ac-emisora.cer"
            className="rounded-md border border-slate-300 px-3 py-2 text-center text-sm">3 · ac-emisora.cer (cadena)</a>
          <button onClick={() => guardar('LEEME.txt', leeme(numero, cert.serie, vence), 'text/plain;charset=utf-8')}
            className="rounded-md border border-slate-300 px-3 py-2 text-sm">4 · LEEME.txt (instrucciones)</button>
        </div>
        <p className="mt-4 text-xs text-slate-500">
          El .key solo se puede volver a descargar mientras esta página siga abierta. Después, LLAVE METRO ya no lo
          tiene: nunca lo tuvo.
        </p>
        <Boton className="mt-4" onClick={alEmitir}>Ya guardé mis archivos</Boton>
      </div>
    )
  }

  return (
    <form onSubmit={generar}>
      {error && <Aviso>{error}</Aviso>}
      <p className="mb-3 text-sm text-slate-700">
        Tu llave se genera <strong>en este equipo</strong>. Elige una contraseña para protegerla: no se envía a ningún
        lado y nadie la puede recuperar.
      </p>
      <Campo etiqueta="Contraseña de la llave" name="contrasena_llave" type="password" required value={contrasena}
        onChange={(e) => setContrasena(e.target.value)} autoComplete="new-password" />
      <Campo etiqueta="Repítela" name="repetida_llave" type="password" required value={repetida}
        onChange={(e) => setRepetida(e.target.value)} autoComplete="new-password" />
      {contrasena && (
        <ul className="mb-3 text-xs">
          {problemas.length === 0
            ? <li className="text-green-700">✔ La contraseña cumple las reglas</li>
            : problemas.map((p) => <li key={p} className="text-amber-800">• {p}</li>)}
        </ul>
      )}
      <Campo etiqueta="Contraseña de tu CUENTA (para confirmar que eres tú)" name="cuenta" type="password" required
        value={cuenta} onChange={(e) => setCuenta(e.target.value)} autoComplete="current-password" />
      <label className="mb-4 flex items-start gap-2 text-sm">
        <input type="checkbox" checked={entiendo} onChange={(e) => setEntiendo(e.target.checked)} className="mt-1" />
        Entiendo que si pierdo mi archivo .key o su contraseña, nadie puede recuperarlos y tendré que tramitar un
        certificado nuevo.
      </label>
      <Boton disabled={problemas.length > 0 || !entiendo || !cuenta}>Generar mi firma</Boton>
    </form>
  )
}
