import { useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { certificados, MOTIVOS_TITULAR, type Certificado } from '../api/certificados'
import { Aviso, Boton, Campo } from './ui'

/** "Perdí mi USB": el titular revoca su certificado al instante. Es definitivo; lo ya firmado sigue válido. */
export function RevocarCertificado({ cert, alTerminar, alCancelar }: {
  cert: Certificado
  alTerminar: () => void
  alCancelar: () => void
}) {
  const [motivo, setMotivo] = useState('perdida_medio')
  const [detalle, setDetalle] = useState('')
  const [contrasena, setContrasena] = useState('')
  const [entiendo, setEntiendo] = useState(false)
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)

  async function enviar(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setOcupado(true)
    try {
      await certificados.revocar(cert.id, motivo, detalle, contrasena)
      alTerminar()
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo revocar')
    } finally {
      setOcupado(false)
    }
  }

  return (
    <form onSubmit={enviar} className="mt-3 rounded-control border border-error/40 bg-error-fondo/40 p-3">
      <h4 className="mb-2 font-medium text-error">Revocar mi certificado</h4>
      {error && <Aviso>{error}</Aviso>}
      <label className="mb-1 block text-sm font-medium">¿Qué pasó?</label>
      <select value={motivo} onChange={(e) => setMotivo(e.target.value)}
        className="mb-3 w-full rounded-control border border-riel px-2 py-2 text-sm">
        {Object.entries(MOTIVOS_TITULAR).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <Campo etiqueta="Detalle (opcional)" name="detalle" value={detalle} onChange={(e) => setDetalle(e.target.value)} />
      <Campo etiqueta="Contraseña de tu CUENTA" name="cuenta" type="password" required value={contrasena}
        onChange={(e) => setContrasena(e.target.value)} autoComplete="current-password" />
      <label className="mb-3 flex items-start gap-2 text-sm">
        <input type="checkbox" checked={entiendo} onChange={(e) => setEntiendo(e.target.checked)} className="mt-1" />
        Entiendo que es DEFINITIVO: desde ahora nadie puede firmar con este certificado. Lo que ya firmé sigue siendo
        válido. Para volver a firmar tendré que tramitar uno nuevo.
      </label>
      <div className="flex gap-2">
        <Boton disabled={!entiendo || !contrasena || ocupado} className="bg-error hover:bg-error">
          {ocupado ? 'Revocando…' : 'Revocar ahora'}
        </Boton>
        <button type="button" onClick={alCancelar} className="w-full rounded-control border border-riel bg-placa py-2.5 text-sm font-semibold hover:border-tinta-2">
          Cancelar
        </button>
      </div>
    </form>
  )
}
