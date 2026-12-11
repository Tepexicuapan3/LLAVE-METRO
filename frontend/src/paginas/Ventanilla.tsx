import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { biometria, NOMBRE_POSICION, type Comprobacion, type Emitido, type EnVentanilla } from '../api/biometria'
import { certificados } from '../api/certificados'
import { CapturaBiometrica } from '../componentes/CapturaBiometrica'
import { Aviso, Boton, Campo, Marco, Tarjeta } from '../componentes/ui'
import { guardarEnUsb, leeme } from '../lib/descargas'
import { generarFirma, problemasContrasena, type FirmaNueva } from '../lib/llave'

/**
 * Ventanilla de emisión (OFICIAL_EMISION). Orden deliberado:
 *   1. comparar huella/iris 1:1 → comprobación de un solo uso
 *   2. el TITULAR teclea la contraseña de su llave (el oficial no la ve; no sale de este navegador)
 *   3. generar la llave aquí → guardar el .key en la USB
 *   4. mandar la CSR + la comprobación → guardar .cer, ac-emisora.cer y LEEME.txt en la USB → comprobante
 * Si la emisión falla después del paso 3, el .key queda huérfano (no sirve): al revés quedaría un certificado sin llave.
 */
export function Ventanilla() {
  const [q, setQ] = useState('')
  const [lista, setLista] = useState<EnVentanilla[]>([])
  const [elegido, setElegido] = useState<EnVentanilla | null>(null)
  const [error, setError] = useState('')

  const buscar = useCallback(async (texto: string) => {
    try {
      setLista(await biometria.ventanilla(texto))
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo consultar')
    }
  }, [])

  useEffect(() => {
    void buscar('')
  }, [buscar])

  return (
    <Marco ancho="max-w-5xl">
      <h1 className="mb-6 text-2xl font-semibold">Ventanilla de emisión</h1>
      {error && <Aviso>{error}</Aviso>}
      {elegido ? (
        <Atencion exp={elegido} terminar={() => {
          setElegido(null)
          void buscar(q.trim())
        }} />
      ) : (
        <Tarjeta titulo="Expedientes aprobados">
          <form onSubmit={(e) => { e.preventDefault(); void buscar(q.trim()) }} className="mb-4 flex gap-2">
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Número, nombre o CURP"
              className="min-w-0 flex-1 rounded-control border border-riel px-3 py-2 text-sm" />
            <button className="rounded-control bg-marca font-semibold hover:bg-marca-oscura px-3 py-2 text-sm text-white">Buscar</button>
          </form>
          <ul className="divide-y divide-riel">
            {lista.map((e) => (
              <li key={e.id} className="flex items-center justify-between gap-4 py-3">
                <div>
                  <p className="font-mono text-sm">{e.titular.numero_empleado}</p>
                  <p className="text-sm">{e.titular.nombre_completo}</p>
                  {!e.puede_emitir && <p className="text-xs text-alerta">{e.motivo}</p>}
                </div>
                <button disabled={!e.puede_emitir} onClick={() => setElegido(e)}
                  className="rounded-control bg-marca font-semibold hover:bg-marca-oscura px-3 py-2 text-sm text-white disabled:opacity-40">Atender</button>
              </li>
            ))}
          </ul>
          {lista.length === 0 && <p className="py-4 text-sm text-tinta-2">No hay expedientes aprobados.</p>}
        </Tarjeta>
      )}
    </Marco>
  )
}

type Paso =
  | { tipo: 'comparar' }
  | { tipo: 'contrasena'; comp: Comprobacion }
  | { tipo: 'generando' }
  | { tipo: 'enviar'; comp: Comprobacion; firma: FirmaNueva }
  | { tipo: 'lista'; firma: FirmaNueva; emitido: Emitido; comp: Comprobacion }

function Atencion({ exp, terminar }: { exp: EnVentanilla; terminar: () => void }) {
  const t = exp.titular
  const [paso, setPaso] = useState<Paso>({ tipo: 'comparar' })
  const [aviso, setAviso] = useState('')
  const [error, setError] = useState('')

  async function emitir(comp: Comprobacion, firma: FirmaNueva) {
    setError('')
    try {
      const emitido = await biometria.emitir(exp.id, firma.csrPem, comp.id)
      setPaso({ tipo: 'lista', firma, emitido, comp })
    } catch (e) {
      setPaso({ tipo: 'enviar', comp, firma })
      setError(e instanceof ErrorApi ? e.message : 'No se pudo emitir el certificado')
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_3fr]">
      <Tarjeta titulo="Titular">
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-tinta-2">Número</dt><dd className="font-mono">{t.numero_empleado}</dd>
          <dt className="text-tinta-2">Nombre</dt><dd>{t.nombre_completo}</dd>
          <dt className="text-tinta-2">CURP</dt><dd className="font-mono">{t.curp ?? '—'}</dd>
          <dt className="text-tinta-2">Validó</dt><dd>{exp.verificador}</dd>
          <dt className="text-tinta-2">Aprobó</dt><dd>{exp.aprobador}</dd>
        </dl>
        <p className="mt-4 mb-1 text-xs uppercase text-tinta-2">Enrolado</p>
        <ul className="text-sm">
          {exp.enrolados.map((e) => <li key={e.id}>{e.modalidad} · {NOMBRE_POSICION[e.posicion] ?? e.posicion}</li>)}
        </ul>
        {paso.tipo !== 'lista' && (
          <button onClick={terminar} className="mt-4 text-sm underline">← Volver a la lista</button>
        )}
      </Tarjeta>

      <Tarjeta>
        {error && <Aviso>{error}</Aviso>}
        {paso.tipo === 'comparar' && (
          <>
            <h2 className="mb-2 text-lg font-semibold">1 · Comprobar identidad</h2>
            <p className="mb-3 text-sm text-tinta-2">Pide al titular que ponga el dedo (o mire la cámara de iris).</p>
            {aviso && <Aviso>{aviso}</Aviso>}
            <CapturaBiometrica boton="Comparar" soloAutorizan alCapturar={async (m, p, muestra) => {
              const comp = await biometria.comparar(exp.id, m, p, muestra)
              if (comp.resultado === 'COINCIDE') {
                setAviso('')
                setPaso({ tipo: 'contrasena', comp })
              } else {
                setAviso('NO COINCIDE. Pide que vuelva a intentarlo o revisa su identidad.')
                return false
              }
            }} />
          </>
        )}
        {paso.tipo === 'contrasena' && (
          <ContrasenaTitular numero={t.numero_empleado} comp={paso.comp}
            alGenerar={async (contrasena) => {
              setError('')
              setPaso({ tipo: 'generando' })
              try {
                const firma = await generarFirma(contrasena, t.numero_empleado)
                if (!await guardarEnUsb(`${t.numero_empleado}.key`, firma.llave, 'application/pkcs8')) {
                  setPaso({ tipo: 'enviar', comp: paso.comp, firma })
                  setError('No se guardó el .key. Vuelve a guardarlo en la USB antes de continuar.')
                  return
                }
                await emitir(paso.comp, firma)
              } catch (e) {
                setPaso({ tipo: 'contrasena', comp: paso.comp })
                setError(e instanceof Error ? e.message : 'No se pudo generar la llave')
              }
            }} />
        )}
        {paso.tipo === 'generando' && <Aviso tipo="info">Generando la llave en este equipo… No cierres la página.</Aviso>}
        {paso.tipo === 'enviar' && (
          <div>
            <Aviso tipo="info">La llave ya existe, falta emitir el certificado. No hace falta generar otra.</Aviso>
            <div className="flex gap-2">
              <Boton onClick={() => void guardarEnUsb(`${t.numero_empleado}.key`, paso.firma.llave, 'application/pkcs8')}>
                Guardar el .key otra vez
              </Boton>
              <Boton onClick={() => void emitir(paso.comp, paso.firma)}>Emitir certificado</Boton>
            </div>
            <p className="mt-3 text-xs text-tinta-2">Si la comparación venció, vuelve a la lista y empieza de nuevo.</p>
          </div>
        )}
        {paso.tipo === 'lista' && (
          <Entrega numero={t.numero_empleado} firma={paso.firma} emitido={paso.emitido} comp={paso.comp}
            terminar={terminar} />
        )}
      </Tarjeta>
    </div>
  )
}

/** Pantalla que se voltea HACIA EL TITULAR: él escribe su contraseña. Nunca se manda al servidor. */
function ContrasenaTitular({ numero, comp, alGenerar }: {
  numero: string
  comp: Comprobacion
  alGenerar: (contrasena: string) => Promise<void>
}) {
  const [contrasena, setContrasena] = useState('')
  const [repetida, setRepetida] = useState('')
  const [entiendo, setEntiendo] = useState(false)
  const problemas = problemasContrasena(contrasena, repetida, numero)

  function enviar(ev: FormEvent) {
    ev.preventDefault()
    if (problemas.length || !entiendo) return
    const c = contrasena
    setContrasena('')
    setRepetida('')
    void alGenerar(c)
  }

  return (
    <form onSubmit={enviar}>
      <Aviso tipo="ok">✔ Identidad comprobada ({comp.modalidad === 'IRIS' ? 'iris' : 'huella'}, {comp.puntaje}).
        Válida hasta las {new Date(comp.vence).toLocaleTimeString('es-MX')}.</Aviso>
      <h2 className="mb-1 text-lg font-semibold">2 · Turno del titular</h2>
      <p className="mb-4 rounded-control bg-alerta-fondo p-3 text-sm text-alerta">
        <strong>Oficial: voltee la pantalla hacia el titular.</strong> La contraseña la escribe SOLO el titular. No se
        envía a ningún servidor y nadie la puede recuperar.
      </p>
      <Campo etiqueta="Contraseña de tu llave" name="contrasena_llave" type="password" required value={contrasena}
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
      <label className="mb-4 flex items-start gap-2 text-sm">
        <input type="checkbox" checked={entiendo} onChange={(e) => setEntiendo(e.target.checked)} className="mt-1" />
        Entiendo que si pierdo mi archivo .key o su contraseña, nadie puede recuperarlos y tendré que tramitar un
        certificado nuevo.
      </label>
      <Boton disabled={problemas.length > 0 || !entiendo}>3 · Generar mi firma y guardarla en la USB</Boton>
    </form>
  )
}

function base64ABytes(b64: string): Uint8Array {
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))
}

function Entrega({ numero, firma, emitido, comp, terminar }: {
  numero: string
  firma: FirmaNueva
  emitido: Emitido
  comp: Comprobacion
  terminar: () => void
}) {
  const [guardados, setGuardados] = useState<Record<string, boolean>>({ key: true })
  const [error, setError] = useState('')
  const vence = new Date(emitido.vigente_hasta).toLocaleDateString('es-MX')

  async function guardar(clave: string, accion: () => Promise<boolean>) {
    setError('')
    try {
      if (await accion()) setGuardados((g) => ({ ...g, [clave]: true }))
    } catch {
      setError('No se pudo guardar el archivo')
    }
  }

  const archivos: [string, string, () => Promise<boolean>][] = [
    ['key', `${numero}.key (llave privada)`, () => guardarEnUsb(`${numero}.key`, firma.llave, 'application/pkcs8')],
    ['cer', `${numero}.cer (certificado)`,
      () => guardarEnUsb(`${numero}.cer`, base64ABytes(emitido.cer_b64), 'application/pkix-cert')],
    ['cadena', 'ac-emisora.cer (cadena)', async () => {
      const r = await fetch(certificados.urlCadena)
      return guardarEnUsb('ac-emisora.cer', new Uint8Array(await r.arrayBuffer()), 'application/pkix-cert')
    }],
    ['leeme', 'LEEME.txt (instrucciones)',
      () => guardarEnUsb('LEEME.txt', leeme(numero, emitido.serie, vence), 'text/plain;charset=utf-8')],
  ]
  const completo = archivos.every(([k]) => guardados[k])

  return (
    <div>
      <Aviso tipo="ok">4 · Certificado emitido. Guarda los cuatro archivos en la USB del titular.</Aviso>
      {error && <Aviso>{error}</Aviso>}
      <div className="mb-4 grid gap-2 sm:grid-cols-2 print:hidden">
        {archivos.map(([k, texto, accion]) => (
          <button key={k} onClick={() => void guardar(k, accion)}
            className={`rounded-control border px-3 py-2 text-sm ${guardados[k] ? 'border-ok/40 bg-ok-fondo' : 'border-riel'}`}>
            {guardados[k] ? '✔ ' : ''}{texto}
          </button>
        ))}
      </div>
      <section className="mb-4 rounded-control border border-riel p-4 text-sm">
        <h3 className="mb-2 font-semibold">Comprobante de entrega · LLAVE METRO (PRUEBAS)</h3>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="text-tinta-2">Titular</dt><dd>{emitido.nombre_completo} · #{numero}</dd>
          <dt className="text-tinta-2">Serie</dt><dd className="break-all font-mono text-xs">{emitido.serie}</dd>
          <dt className="text-tinta-2">Huella SHA-256</dt><dd className="break-all font-mono text-xs">{emitido.huella_sha256}</dd>
          <dt className="text-tinta-2">Vigente hasta</dt><dd>{vence}</dd>
          <dt className="text-tinta-2">Biometría</dt><dd>{comp.modalidad} · {comp.puntaje}</dd>
          <dt className="text-tinta-2">Fecha</dt><dd>{new Date().toLocaleString('es-MX')}</dd>
        </dl>
        <p className="mt-3 text-xs text-tinta-2">Este comprobante no contiene la contraseña de la llave.</p>
      </section>
      <div className="flex gap-2 print:hidden">
        <Boton onClick={() => window.print()} className="bg-placa !text-tinta border border-riel">Imprimir comprobante</Boton>
        <Boton disabled={!completo} onClick={terminar}>Terminar</Boton>
      </div>
      {!completo && <p className="mt-2 text-xs text-tinta-2">"Terminar" se habilita cuando estén guardados los cuatro
        archivos. El .key deja de existir al salir de esta pantalla.</p>}
    </div>
  )
}
