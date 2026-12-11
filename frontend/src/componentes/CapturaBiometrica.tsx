import { useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { biometria, NOMBRE_POSICION, type Catalogo, type Modalidad, type Muestra } from '../api/biometria'
import { EscanerBiometrico, type EstadoEscaner } from './EscanerBiometrico'
import { Aviso, Boton } from './ui'

/**
 * Captura de una muestra. Con el driver `simulado` el "lector" es un campo de texto: escribe el número de empleado
 * de quien pone el dedo (otro número = huella ajena). Con lectores reales, aquí se llamará al agente local.
 */
export function CapturaBiometrica({ boton, soloAutorizan = false, alCapturar }: {
  boton: string
  /** En la ventanilla solo huella e iris: el rostro no autoriza */
  soloAutorizan?: boolean
  /** Devuelve false si la lectura fue buena pero la muestra NO coincide (el escáner se pone en rojo). */
  alCapturar: (modalidad: Modalidad, posicion: string, muestra: Muestra) => Promise<void | boolean>
}) {
  const [catalogo, setCatalogo] = useState<Catalogo | null>(null)
  const [modalidad, setModalidad] = useState<Modalidad>('FINGERPRINT')
  const [posicion, setPosicion] = useState('INDICE_DERECHO')
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [lectura, setLectura] = useState<EstadoEscaner>('reposo')

  useEffect(() => {
    biometria.catalogo().then(setCatalogo).catch(() => setError('No se pudo consultar el catálogo biométrico'))
  }, [])

  if (!catalogo) return error ? <Aviso>{error}</Aviso> : <p className="text-sm text-tinta-2">Preparando lector…</p>
  const modalidades = (Object.keys(catalogo.modalidades) as Modalidad[])
    .filter((m) => !soloAutorizan || catalogo.autorizan.includes(m))

  async function capturar(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setOcupado(true)
    setLectura('leyendo')
    try {
      const coincide = await alCapturar(modalidad, posicion, { tipo: 'simulada', token: token.trim() })
      setToken('')
      setLectura(coincide === false ? 'no_coincide' : 'coincide')
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo capturar')
      setLectura('no_coincide')
    } finally {
      setOcupado(false)
    }
  }

  return (
    <form onSubmit={capturar} className="rounded-control border border-riel p-3">
      {error && <Aviso>{error}</Aviso>}
      <EscanerBiometrico key={modalidad} modalidad={modalidad} estado={lectura} className="mx-auto mb-3 max-w-[200px]"
        texto={{ reposo: NOMBRE_POSICION[posicion] ?? posicion, leyendo: 'Leyendo muestra…', coincide: 'Muestra leída',
          no_coincide: error ? 'Lectura rechazada' : 'No coincide' }[lectura]} />
      <div className="mb-3 grid grid-cols-2 gap-2">
        <select value={modalidad} aria-label="Modalidad" className="rounded-control border border-riel px-2 py-2 text-sm"
          onChange={(e) => {
            const m = e.target.value as Modalidad
            setModalidad(m)
            setPosicion(catalogo.posiciones[m][0])
            setLectura('reposo')
          }}>
          {modalidades.map((m) => (
            <option key={m} value={m}>
              {catalogo.modalidades[m]}{catalogo.autorizan.includes(m) ? '' : ' (solo apoyo)'}
            </option>
          ))}
        </select>
        <select value={posicion} onChange={(e) => setPosicion(e.target.value)} aria-label="Posición"
          className="rounded-control border border-riel px-2 py-2 text-sm">
          {catalogo.posiciones[modalidad].map((p) => <option key={p} value={p}>{NOMBRE_POSICION[p] ?? p}</option>)}
        </select>
      </div>
      {catalogo.driver === 'simulado' && (
        <>
          <label htmlFor="muestra" className="mb-1 block text-sm font-medium">Lector simulado</label>
          <input id="muestra" value={token} onChange={(e) => setToken(e.target.value)} required maxLength={64}
            placeholder="Número de empleado de quien pone el dedo"
            className="mb-1 w-full rounded-control border border-riel px-3 py-2 text-sm" />
          <p className="mb-3 text-xs text-tinta-2">PRUEBAS: escribe otro número para simular una huella ajena.</p>
        </>
      )}
      <Boton ocupado={ocupado}>{ocupado ? 'Leyendo…' : boton}</Boton>
    </form>
  )
}
