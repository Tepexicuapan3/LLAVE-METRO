import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { expedientes, IDENTIFICACIONES, type Accion, type Expediente, type Validacion } from '../api/expedientes'
import { biometria, NOMBRE_POSICION, type EstadoBiometria } from '../api/biometria'
import { CapturaBiometrica } from '../componentes/CapturaBiometrica'
import { Insignia, LineaDeTiempo } from '../componentes/Expediente'
import { Aviso, Boton, Marco, Tarjeta } from '../componentes/ui'
import { sha256Hex } from '../lib/descargas'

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
              className="rounded-control border border-riel px-2 py-2 text-sm">
              <option value="">Todos</option>
              {Object.entries(estados).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Número, nombre o CURP"
              className="min-w-0 flex-1 rounded-control border border-riel px-3 py-2 text-sm" />
            <button className="rounded-control bg-marca font-semibold hover:bg-marca-oscura px-3 py-2 text-sm text-white">Buscar</button>
          </form>
          <ul className="divide-y divide-riel">
            {lista.map((e) => (
              <li key={e.id}>
                <button onClick={() => void abrir(e.id)}
                  className={`w-full px-2 py-3 text-left hover:bg-anden ${elegido?.id === e.id ? 'bg-anden' : ''}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-sm">{e.titular.numero_empleado}</span>
                    <Insignia estado={e.estado} texto={e.estado_texto} />
                  </div>
                  <p className="text-sm text-tinta-2">{e.titular.nombre_completo}</p>
                  <p className="text-xs text-tinta-2">actualizado {new Date(e.actualizado).toLocaleString('es-MX')}</p>
                </button>
              </li>
            ))}
          </ul>
          {lista.length === 0 && <p className="py-4 text-sm text-tinta-2">No hay expedientes con ese filtro.</p>}
        </Tarjeta>
        {elegido ? (
          <Detalle exp={elegido} alCambiar={(nuevo) => {
            setElegido(nuevo)
            void buscar(estado, q.trim())
          }} />
        ) : (
          <Tarjeta><p className="text-sm text-tinta-2">Elige un expediente de la lista.</p></Tarjeta>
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
      <p className="mb-2 text-xs uppercase text-tinta-2">Compara con la identificación en persona</p>
      <dl className="mb-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-control bg-anden p-3 text-sm">
        <dt className="text-tinta-2">Número</dt><dd className="font-mono">{t.numero_empleado}</dd>
        <dt className="text-tinta-2">Nombre(s)</dt><dd>{t.nombre}</dd>
        <dt className="text-tinta-2">Apellido paterno</dt><dd>{t.apellido_paterno}</dd>
        <dt className="text-tinta-2">Apellido materno</dt><dd>{t.apellido_materno || '—'}</dd>
        <dt className="text-tinta-2">CURP</dt><dd className="font-mono">{t.curp ?? '—'}</dd>
        <dt className="text-tinta-2">Correo</dt><dd>{t.correo}</dd>
      </dl>
      {exp.verificador && <p className="mb-2 text-xs text-tinta-2">Identidad validada por {exp.verificador}</p>}

      <Biometria exp={exp} />

      {exp.acciones.length > 0 && !accion && (
        <div className="mb-4 flex flex-wrap gap-2">
          {exp.acciones.map((a) => (
            <button key={a} onClick={() => setAccion(a)}
              className={`rounded-control px-3 py-2 text-sm font-medium ${
                a === 'rechazar' || a === 'revocar' ? 'border border-error/40 text-error'
                  : a === 'pedir_correccion' ? 'border border-riel' : 'bg-marca font-semibold hover:bg-marca-oscura text-white'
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
    coincide_datos: false, ultimos_digitos: '', vigencia: '', huella_escaneo: '' })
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
    <form onSubmit={confirmar} className="mb-4 rounded-control border border-riel p-4">
      <h3 className="mb-3 font-medium">{ETIQUETA[accion]}</h3>
      {error && <Aviso>{error}</Aviso>}
      {accion === 'validar_identidad' && (
        <>
          <label className="mb-1 block text-sm font-medium">Identificación presentada</label>
          <select value={v.identificacion} onChange={(e) => setV({ ...v, identificacion: e.target.value })}
            className="mb-3 w-full rounded-control border border-riel px-2 py-2 text-sm">
            {IDENTIFICACIONES.map((i) => <option key={i} value={i}>{i.replace('_', ' ')}</option>)}
          </select>
          {casilla('vigente', 'Está vigente')}
          {casilla('coincide_foto', 'La foto corresponde a la persona presente')}
          {casilla('coincide_datos', 'Nombre y CURP coinciden con los datos de arriba')}
          <div className="mb-3 grid grid-cols-2 gap-2">
            <label className="text-sm">
              <span className="mb-1 block font-medium">Últimos 4 del folio</span>
              <input value={v.ultimos_digitos} maxLength={4} required
                onChange={(e) => setV({ ...v, ultimos_digitos: e.target.value.toUpperCase() })}
                className="w-full rounded-control border border-riel px-3 py-2 font-mono text-sm" />
            </label>
            <label className="text-sm">
              <span className="mb-1 block font-medium">Vigente hasta (año)</span>
              <input value={v.vigencia} inputMode="numeric" maxLength={4} required
                onChange={(e) => setV({ ...v, vigencia: e.target.value.replace(/\D/g, '') })}
                className="w-full rounded-control border border-riel px-3 py-2 text-sm" />
            </label>
          </div>
          <label className="mb-1 block text-sm font-medium">Escaneo (opcional)</label>
          <input type="file" accept="image/*,application/pdf" className="mb-1 block w-full text-sm"
            onChange={async (e) => {
              const archivo = e.target.files?.[0]
              setV({ ...v, huella_escaneo: archivo ? await sha256Hex(archivo) : '' })
            }} />
          {v.huella_escaneo && <p className="mb-1 break-all font-mono text-xs text-tinta-2">SHA-256 {v.huella_escaneo}</p>}
          <p className="mb-3 text-xs text-tinta-2">
            El escaneo NO se sube: solo se guarda su huella SHA-256 para reconocerlo después. Tampoco se guarda el folio
            completo ni la imagen de la identificación.
          </p>
        </>
      )}
      {accion === 'aprobar' && (
        <p className="mb-3 text-sm text-tinta-2">
          Se autoriza la emisión del certificado a nombre de <strong>{exp.titular.nombre_completo}</strong>.
        </p>
      )}
      {accion === 'revocar' && (
        <>
          <label className="mb-1 block text-sm font-medium">Motivo de revocación (va en el OCSP y la CRL)</label>
          <select value={motivoRevocacion} onChange={(e) => setMotivoRevocacion(e.target.value)}
            className="mb-3 w-full rounded-control border border-riel px-2 py-2 text-sm">
            {Object.entries(MOTIVOS_REVOCACION).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select>
          <p className="mb-3 text-xs text-error">Definitivo. SIFE dejará de aceptar este certificado en la siguiente firma.</p>
        </>
      )}
      {pideMotivo && (
        <>
          <label className="mb-1 block text-sm font-medium">Motivo (lo verá el titular)</label>
          <textarea value={motivo} onChange={(e) => setMotivo(e.target.value)} rows={3} required minLength={10}
            className="mb-3 w-full rounded-control border border-riel px-3 py-2 text-sm" />
        </>
      )}
      {accion === 'rechazar' && (
        <label className="mb-3 flex items-start gap-2 text-sm text-error">
          <input type="checkbox" checked={suplantacion} onChange={(e) => setSuplantacion(e.target.checked)}
            className="mt-1" />
          Suplantación: la persona no es quien dice. Se desactiva la cuenta y se liberan el número y la CURP para la
          persona real.
        </label>
      )}
      <div className="flex gap-2">
        <Boton disabled={ocupado}>Confirmar</Boton>
        <button type="button" onClick={cerrar} className="w-full rounded-control border border-riel bg-placa py-2.5 text-sm font-semibold hover:border-tinta-2">
          Cancelar
        </button>
      </div>
    </form>
  )
}

/** Biometría del titular: el verificador la enrola mientras valida la identidad, con la persona presente. */
function Biometria({ exp }: { exp: Expediente }) {
  const [estado, setEstado] = useState<EstadoBiometria | null>(null)
  const puedeEnrolar = exp.estado === 'EN_REVISION' && exp.acciones.includes('validar_identidad')

  useEffect(() => {
    setEstado(null)
    biometria.enrolados(exp.id).then(setEstado).catch(() => setEstado({ consentimiento: false, enrolados: [] }))
  }, [exp.id, exp.estado])

  const enrolados = estado?.enrolados
  return (
    <div className="mb-4 rounded-control border border-riel p-3">
      <h3 className="mb-2 text-sm font-medium">Biometría</h3>
      {estado === null && <p className="text-sm text-tinta-2">Consultando…</p>}
      {estado && !estado.consentimiento && (
        <p className="mb-2 text-sm text-alerta">El titular todavía no acepta el tratamiento de sus datos biométricos.
          Pídele que lo haga desde su cuenta, en «Mi trámite», antes de enrolar.</p>
      )}
      {enrolados?.length === 0 && estado?.consentimiento && (
        <p className="mb-2 text-sm text-alerta">Sin enrolar. Para validar la identidad hace falta al menos una huella o
          un iris.</p>
      )}
      {enrolados && enrolados.length > 0 && (
        <ul className="mb-3 text-sm">
          {enrolados.map((e) => (
            <li key={e.id}>✔ {e.modalidad === 'FINGERPRINT' ? 'Huella' : e.modalidad === 'IRIS' ? 'Iris' : 'Rostro'}
              {' · '}{NOMBRE_POSICION[e.posicion] ?? e.posicion}
              <span className="text-xs text-tinta-2"> — por {e.verificador}, {new Date(e.creado).toLocaleString('es-MX')}</span>
            </li>
          ))}
        </ul>
      )}
      {puedeEnrolar && estado?.consentimiento && (
        <CapturaBiometrica boton="Enrolar"
          alCapturar={async (m, p, muestra) => setEstado(await biometria.enrolar(exp.id, m, p, muestra))} />
      )}
    </div>
  )
}
