import { useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { certificados, type Certificado } from '../api/certificados'
import { guardar } from '../lib/descargas'
import { generarFirma, problemasContrasena, type FirmaNueva } from '../lib/llave'
import { ArchivosFirma } from './ArchivosFirma'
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
            className="w-full rounded-control border border-riel bg-placa py-2.5 text-sm font-semibold hover:border-tinta-2">Descargar el .key otra vez</button>
        </div>
      </form>
    )
  }

  if (paso.tipo === 'lista') {
    return (
      <div>
        <ArchivosFirma numero={numero} llave={paso.firma.llave} cert={paso.cert}
          titulo="¡Listo! Tu certificado fue emitido." />
        <Boton className="mt-4" onClick={alEmitir}>Ya guardé mis archivos</Boton>
      </div>
    )
  }

  return (
    <form onSubmit={generar}>
      {error && <Aviso>{error}</Aviso>}
      <p className="mb-3 text-sm text-tinta-2">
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
            ? <li className="text-ok">✔ La contraseña cumple las reglas</li>
            : problemas.map((p) => <li key={p} className="text-alerta">• {p}</li>)}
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
