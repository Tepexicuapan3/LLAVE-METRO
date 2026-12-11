import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { EXPLICACION, expedientes, type CambiosDatos, type DatosTitular, type MiExpediente } from '../api/expedientes'
import { biometria } from '../api/biometria'
import { Insignia, LineaDeTiempo } from './Expediente'
import { GenerarFirma } from './GenerarFirma'
import { MisCertificados } from './MisCertificados'
import { Aviso, Boton, Campo, Tarjeta } from './ui'

export function MiTramite() {
  const [mio, setMio] = useState<MiExpediente | null>(null)
  const [error, setError] = useState('')
  const [editando, setEditando] = useState(false)
  const [ocupado, setOcupado] = useState(false)

  const cargar = useCallback(() => {
    expedientes
      .mio()
      .then(setMio)
      .catch((e: unknown) => setError(e instanceof ErrorApi ? e.message : 'No se pudo consultar tu trámite'))
  }, [])

  useEffect(cargar, [cargar])

  async function hacer(accion: () => Promise<unknown>) {
    setError('')
    setOcupado(true)
    try {
      await accion()
      cargar()
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'Ocurrió un error inesperado')
    } finally {
      setOcupado(false)
    }
  }

  if (!mio) return <Tarjeta titulo="Mi trámite">{error ? <Aviso>{error}</Aviso> : <p className="text-sm">…</p>}</Tarjeta>
  const exp = mio.expediente

  return (
    <Tarjeta titulo="Mi trámite">
      {error && <Aviso>{error}</Aviso>}
      {!exp && (
        <>
          <p className="mb-4 text-sm text-tinta-2">Todavía no tienes un trámite para obtener tu certificado.</p>
          <Boton disabled={ocupado} onClick={() => void hacer(expedientes.abrir)}>Iniciar trámite</Boton>
        </>
      )}
      {exp && (
        <>
          <div className="mb-3 flex items-center justify-between">
            <Insignia estado={exp.estado} texto={exp.estado_texto} />
            <span className="text-xs text-tinta-2">desde {new Date(exp.creado).toLocaleDateString('es-MX')}</span>
          </div>
          <p className="mb-3 text-sm text-tinta-2">{EXPLICACION[exp.estado]}</p>
          {exp.motivo && (
            <Aviso tipo={exp.estado === 'RECHAZADO' ? 'error' : 'info'}>
              <strong>Motivo:</strong> {exp.motivo}
            </Aviso>
          )}
          {mio.datos_editables && !editando && (
            <button onClick={() => setEditando(true)} className="mb-3 text-sm underline">
              Corregir mis datos
            </button>
          )}
          {editando && (
            <EditarDatos
              inicial={exp.titular}
              alTerminar={() => {
                setEditando(false)
                cargar()
              }}
            />
          )}
          {mio.emision_presencial && !mio.consentimiento_biometrico
            && ['REGISTRADO', 'EN_REVISION', 'PENDIENTE_DE_CORRECCION'].includes(exp.estado) && (
            <ConsentimientoBiometrico alAceptar={() => void hacer(biometria.consentir)} ocupado={ocupado} />
          )}
          {exp.estado === 'APROBADO' && mio.emision_presencial && (
            <Aviso tipo="ok">
              Lleva tu identificación oficial y una memoria USB a la ventanilla. Ahí comprobamos tu huella y TÚ eliges
              la contraseña de tu llave: nadie más la conoce.
            </Aviso>
          )}
          {exp.estado === 'APROBADO' && !mio.emision_presencial && (
            <div className="mb-4 rounded-control border border-ok/40 p-3">
              <h3 className="mb-2 font-medium">Generar mi firma</h3>
              <GenerarFirma numero={exp.titular.numero_empleado} alEmitir={cargar} />
            </div>
          )}
          {(exp.estado === 'CERTIFICADO_EMITIDO' || exp.estado === 'CERTIFICADO_REVOCADO') && (
            <MisCertificados numero={exp.titular.numero_empleado} alCambiar={cargar} />
          )}
          {exp.acciones.includes('enviar') && !editando && (
            <Boton disabled={ocupado} onClick={() => void hacer(expedientes.enviar)}>
              {exp.estado === 'PENDIENTE_DE_CORRECCION' ? 'Volver a enviar' : 'Enviar a revisión'}
            </Boton>
          )}
          {!mio.abierto && (
            <Boton disabled={ocupado} className="mt-3" onClick={() => void hacer(expedientes.abrir)}>
              Iniciar un trámite nuevo
            </Boton>
          )}
          {exp.eventos && exp.eventos.length > 0 && (
            <details className="mt-4">
              <summary className="cursor-pointer text-sm text-tinta-2">Historial</summary>
              <div className="mt-3">
                <LineaDeTiempo eventos={exp.eventos} />
              </div>
            </details>
          )}
        </>
      )}
    </Tarjeta>
  )
}

/** Consentimiento EXPRESO para datos sensibles: lo da el titular, desde su cuenta, antes de ir con el verificador. */
function ConsentimientoBiometrico({ alAceptar, ocupado }: { alAceptar: () => void; ocupado: boolean }) {
  const [acepto, setAcepto] = useState(false)
  return (
    <div className="mb-4 rounded-control border border-alerta/40 bg-alerta-fondo p-3 text-sm">
      <h3 className="mb-2 font-medium">Tus datos biométricos</h3>
      <p className="mb-2">
        El verificador registrará tu huella o tu iris para comprobar en la ventanilla que eres tú. Se guarda una
        plantilla cifrada, nunca una imagen, y solo sirve para tu firma electrónica. Tu huella NO es tu llave.
      </p>
      <a href="/aviso-privacidad" target="_blank" rel="noreferrer" className="mb-2 block underline">
        Leer el aviso de privacidad (sección «Datos biométricos»)
      </a>
      <label className="mb-3 flex items-start gap-2">
        <input type="checkbox" checked={acepto} onChange={(e) => setAcepto(e.target.checked)} className="mt-1" />
        Acepto expresamente el tratamiento de mis datos biométricos para la emisión de mi firma electrónica.
      </label>
      <Boton disabled={!acepto || ocupado} onClick={alAceptar}>Dar mi consentimiento</Boton>
    </div>
  )
}

function EditarDatos({ inicial, alTerminar }: { inicial: DatosTitular; alTerminar: () => void }) {
  const [d, setD] = useState<CambiosDatos>({
    nombre: inicial.nombre, apellido_paterno: inicial.apellido_paterno, apellido_materno: inicial.apellido_materno,
    curp: inicial.curp ?? '', correo: inicial.correo, telefono: inicial.telefono,
  })
  const [campos, setCampos] = useState<Record<string, string[]>>({})
  const [error, setError] = useState('')

  async function guardar(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setCampos({})
    try {
      await expedientes.actualizarDatos(d)
      alTerminar()
    } catch (e) {
      if (e instanceof ErrorApi) {
        setError(e.message)
        setCampos(e.campos)
      }
    }
  }

  const campo = (k: keyof CambiosDatos, etiqueta: string) => (
    <Campo etiqueta={etiqueta} name={k} value={d[k] ?? ''} errores={campos[k]}
      onChange={(e) => setD({ ...d, [k]: e.target.value })} />
  )

  return (
    <form onSubmit={guardar} className="mb-4 rounded-control border border-riel p-3">
      {error && <Aviso>{error}</Aviso>}
      {campo('nombre', 'Nombre(s)')}
      {campo('apellido_paterno', 'Apellido paterno')}
      {campo('apellido_materno', 'Apellido materno')}
      {campo('curp', 'CURP')}
      {campo('correo', 'Correo')}
      {campo('telefono', 'Teléfono')}
      <div className="flex gap-2">
        <Boton>Guardar</Boton>
        <button type="button" onClick={alTerminar} className="w-full rounded-control border border-riel bg-placa py-2.5 text-sm font-semibold hover:border-tinta-2">
          Cancelar
        </button>
      </div>
    </form>
  )
}
