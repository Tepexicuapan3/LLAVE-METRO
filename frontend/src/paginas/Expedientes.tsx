import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { expedientes, IDENTIFICACIONES, type Accion, type Expediente, type Validacion } from '../api/expedientes'
import { Insignia, LineaDeTiempo } from '../componentes/Expediente'
import { Aviso, Boton, Marco, Tarjeta } from '../componentes/ui'

/** Bandeja del personal (verificador, aprobador, auditor). Los botones salen de `acciones`, que calcula el servidor. */
export function Expedientes() {
  const [estado, setEstado] = useState('EN_REVISION')
  const [q, setQ] = useState('')
  const [estados, setEstados] = useState<Record<string, string>>({})
  const [lista, setLista] = useState<Expediente[]>([])
  const [elegido, setElegido] = useState<Expediente | null>(null)
  const [error, setError] = useState('')

  const buscar = useCallback(async (est: string, texto: string) => {
    try {
      const r = await expedientes.lista(est, texto)
      setEstados(r.estados)
      setLista(r.expedientes)
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo consultar')
    }
  }, [])

  useEffect(() => {
    void buscar(estado, '')
  }, [buscar, estado])

  async function abrir(id: string) {
    setError('')
    try {
      setElegido(await expedientes.detalle(id))
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo abrir')
    }
  }

  function enviar(ev: FormEvent) {
    ev.preventDefault()
    void buscar(estado, q.trim())
  }

  return (
    <Marco ancho="max-w-6xl">
      <h1 className="mb-6 text-2xl font-semibold">Expedientes</h1>
      {error && <Aviso>{error}</Aviso>}
      <div className="grid gap-6 lg:grid-cols-[2fr_3fr]">
        <Tarjeta>
          <form onSubmit={enviar} className="mb-4 flex flex-wrap gap-2">
            <select value={estado} onChange={(e) => setEstado(e.target.value)}
              className="rounded-md border border-slate-300 px-2 py-2 text-sm">
              <option value="">Todos</option>
              {Object.entries(estados).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Número, nombre o CURP"
              className="min-w-0 flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm" />
            <button className="rounded-md bg-slate-900 px-3 py-2 text-sm text-white">Buscar</button>
          </form>
          <ul className="divide-y divide-slate-100">
            {lista.map((e) => (
              <li key={e.id}>
                <button onClick={() => void abrir(e.id)}
                  className={`w-full px-2 py-3 text-left hover:bg-slate-50 ${elegido?.id === e.id ? 'bg-slate-100' : ''}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-sm">{e.titular.numero_empleado}</span>
                    <Insignia estado={e.estado} texto={e.estado_texto} />
                  </div>
                  <p className="text-sm text-slate-700">{e.titular.nombre_completo}</p>
                  <p className="text-xs text-slate-500">actualizado {new Date(e.actualizado).toLocaleString('es-MX')}</p>
                </button>
              </li>
            ))}
          </ul>
          {lista.length === 0 && <p className="py-4 text-sm text-slate-500">No hay expedientes con ese filtro.</p>}
        </Tarjeta>
        {elegido ? (
          <Detalle exp={elegido} alCambiar={(nuevo) => {
            setElegido(nuevo)
            void buscar(estado, q.trim())
          }} />
        ) : (
          <Tarjeta><p className="text-sm text-slate-500">Elige un expediente de la lista.</p></Tarjeta>
        )}
      </div>
    </Marco>
  )
}

function Detalle({ exp, alCambiar }: { exp: Expediente; alCambiar: (e: Expediente) => void }) {
  const [accion, setAccion] = useState<Accion | null>(null)
  const t = exp.titular
  return (
    <Tarjeta>
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold">{t.nombre_completo}</h2>
        <Insignia estado={exp.estado} texto={exp.estado_texto} />
      </div>
      <p className="mb-2 text-xs uppercase text-slate-500">Compara con la identificación en persona</p>
      <dl className="mb-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-md bg-slate-50 p-3 text-sm">
        <dt className="text-slate-500">Número</dt><dd className="font-mono">{t.numero_empleado}</dd>
        <dt className="text-slate-500">Nombre(s)</dt><dd>{t.nombre}</dd>
        <dt className="text-slate-500">Apellido paterno</dt><dd>{t.apellido_paterno}</dd>
        <dt className="text-slate-500">Apellido materno</dt><dd>{t.apellido_materno || '—'}</dd>
        <dt className="text-slate-500">CURP</dt><dd className="font-mono">{t.curp ?? '—'}</dd>
        <dt className="text-slate-500">Correo</dt><dd>{t.correo}</dd>
      </dl>
      {exp.verificador && <p className="mb-2 text-xs text-slate-500">Identidad validada por {exp.verificador}</p>}

      {exp.acciones.length > 0 && !accion && (
        <div className="mb-4 flex flex-wrap gap-2">
          {exp.acciones.map((a) => (
            <button key={a} onClick={() => setAccion(a)}
              className={`rounded-md px-3 py-2 text-sm font-medium ${
                a === 'rechazar' || a === 'revocar' ? 'border border-red-300 text-red-700'
                  : a === 'pedir_correccion' ? 'border border-slate-300' : 'bg-slate-900 text-white'
              }`}>
              {ETIQUETA[a]}
            </button>
          ))}
        </div>
      )}
      {accion && <FormularioAccion exp={exp} accion={accion} cerrar={() => setAccion(null)}
        alCambiar={(e) => { setAccion(null); alCambiar(e) }} />}

      {exp.eventos && <LineaDeTiempo eventos={exp.eventos} />}
    </Tarjeta>
  )
}

/** Los de pki.autoridad.MOTIVOS (el aprobador puede usar todos). */
const MOTIVOS_REVOCACION: Record<string, string> = {
  baja: 'Baja del empleado',
  cambio_adscripcion: 'Cambio de adscripción',
  compromiso_llave: 'Llave comprometida',
  perdida_medio: 'Pérdida del medio (USB o equipo)',
  robo: 'Robo del medio',
  error_emision: 'Error en la emisión',
  reemplazado: 'Reemplazado por otro certificado',
  solicitud_titular: 'A solicitud del titular',
}

const ETIQUETA: Record<Accion, string> = {
  enviar: 'Enviar',
  validar_identidad: 'Validar identidad',
  pedir_correccion: 'Pedir corrección',
  rechazar: 'Rechazar',
  aprobar: 'Aprobar emisión',
  revocar: 'Revocar',
}

function FormularioAccion({ exp, accion, cerrar, alCambiar }: {
  exp: Expediente
  accion: Accion
  cerrar: () => void
  alCambiar: (e: Expediente) => void
}) {
  const [motivo, setMotivo] = useState('')
  const [suplantacion, setSuplantacion] = useState(false)
  const [motivoRevocacion, setMotivoRevocacion] = useState('baja')
  const [v, setV] = useState<Validacion>({ identificacion: 'INE', vigente: false, coincide_foto: false,
    coincide_datos: false })
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const pideMotivo = accion === 'pedir_correccion' || accion === 'rechazar' || accion === 'revocar'

  async function confirmar(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setOcupado(true)
    try {
      const datos = accion === 'validar_identidad' ? v
        : accion === 'rechazar' && suplantacion ? { suplantacion }
          : accion === 'revocar' ? { motivo_revocacion: motivoRevocacion } : {}
      alCambiar(await expedientes.transicion(exp.id, accion, motivo, datos))
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'Ocurrió un error inesperado')
    } finally {
      setOcupado(false)
    }
  }

  const casilla = (k: 'vigente' | 'coincide_foto' | 'coincide_datos', texto: string) => (
    <label className="mb-2 flex items-center gap-2 text-sm">
      <input type="checkbox" checked={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.checked })} />
      {texto}
    </label>
  )

  return (
    <form onSubmit={confirmar} className="mb-4 rounded-md border border-slate-300 p-4">
      <h3 className="mb-3 font-medium">{ETIQUETA[accion]}</h3>
      {error && <Aviso>{error}</Aviso>}
      {accion === 'validar_identidad' && (
        <>
          <label className="mb-1 block text-sm font-medium">Identificación presentada</label>
          <select value={v.identificacion} onChange={(e) => setV({ ...v, identificacion: e.target.value })}
            className="mb-3 w-full rounded-md border border-slate-300 px-2 py-2 text-sm">
            {IDENTIFICACIONES.map((i) => <option key={i} value={i}>{i.replace('_', ' ')}</option>)}
          </select>
          {casilla('vigente', 'Está vigente')}
          {casilla('coincide_foto', 'La foto corresponde a la persona presente')}
          {casilla('coincide_datos', 'Nombre y CURP coinciden con los datos de arriba')}
          <p className="mb-3 text-xs text-slate-500">No se guarda el número de la identificación.</p>
        </>
      )}
      {accion === 'aprobar' && (
        <p className="mb-3 text-sm text-slate-700">
          Se autoriza la emisión del certificado a nombre de <strong>{exp.titular.nombre_completo}</strong>.
        </p>
      )}
      {accion === 'revocar' && (
        <>
          <label className="mb-1 block text-sm font-medium">Motivo de revocación (va en el OCSP y la CRL)</label>
          <select value={motivoRevocacion} onChange={(e) => setMotivoRevocacion(e.target.value)}
            className="mb-3 w-full rounded-md border border-slate-300 px-2 py-2 text-sm">
            {Object.entries(MOTIVOS_REVOCACION).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select>
          <p className="mb-3 text-xs text-red-700">Definitivo. SIFE dejará de aceptar este certificado en la siguiente firma.</p>
        </>
      )}
      {pideMotivo && (
        <>
          <label className="mb-1 block text-sm font-medium">Motivo (lo verá el titular)</label>
          <textarea value={motivo} onChange={(e) => setMotivo(e.target.value)} rows={3} required minLength={10}
            className="mb-3 w-full rounded-md border border-slate-300 px-3 py-2 text-sm" />
        </>
      )}
      {accion === 'rechazar' && (
        <label className="mb-3 flex items-start gap-2 text-sm text-red-800">
          <input type="checkbox" checked={suplantacion} onChange={(e) => setSuplantacion(e.target.checked)}
            className="mt-1" />
          Suplantación: la persona no es quien dice. Se desactiva la cuenta y se liberan el número y la CURP para la
          persona real.
        </label>
      )}
      <div className="flex gap-2">
        <Boton disabled={ocupado}>Confirmar</Boton>
        <button type="button" onClick={cerrar} className="w-full rounded-md border border-slate-300 text-sm">
          Cancelar
        </button>
      </div>
    </form>
  )
}
