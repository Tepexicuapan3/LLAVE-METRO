import { useEffect, useState, type FormEvent } from 'react'
import QRCode from 'qrcode'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorApi } from '../api/cliente'
import { cuentas, type RespuestaLogin } from '../api/cuentas'
import { EscanerBiometrico, type EstadoEscaner } from '../componentes/EscanerBiometrico'
import type { Modalidad } from '../api/biometria'
import { Aviso, AvisoPruebas, Boton, Campo, Marca } from '../componentes/ui'
import type { Perfil } from '../api/cuentas'
import { useSesion } from '../sesion'

type Paso =
  | { tipo: 'contrasena' }
  | { tipo: 'cambio' }
  | { tipo: 'alta'; secreto: string; uri: string; qr: string }
  | { tipo: 'codigo' }
  | { tipo: 'dentro' }

/** Cuánto se ve el "coincide" antes de abrir la sesión. */
const CONFIRMACION_MS = 1100
/** En reposo el lector rota entre las tres modalidades que maneja la ventanilla. */
const MODALIDADES: Modalidad[] = ['FINGERPRINT', 'IRIS', 'FACE']
const ROTACION_MS = 4000

const PASO_TEXTO: Record<Paso['tipo'], string> = {
  contrasena: 'Paso 1 de 2 · Contraseña',
  cambio: 'Paso 1 de 2 · Contraseña nueva',
  alta: 'Paso 2 de 2 · Segundo factor',
  codigo: 'Paso 2 de 2 · Código',
  dentro: 'Acceso verificado',
}

const TITULO: Record<Paso['tipo'], string> = {
  contrasena: 'Iniciar sesión',
  cambio: 'Elige tu contraseña',
  alta: 'Configura tu segundo factor',
  codigo: 'Código de verificación',
  dentro: 'Bienvenido',
}

export function Entrar() {
  const { entrar } = useSesion()
  const ir = useNavigate()
  const [paso, setPaso] = useState<Paso>({ tipo: 'contrasena' })
  const [numero, setNumero] = useState('')
  const [contrasena, setContrasena] = useState('')
  const [codigo, setCodigo] = useState('')
  const [nueva, setNueva] = useState('')
  const [repetida, setRepetida] = useState('')
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [errores, setErrores] = useState(0)
  const [modalidad, setModalidad] = useState(0)
  /** Con el foco en un campo, el lector se queda quieto: una imagen que cambia junto a la contraseña distrae. */
  const [escribiendo, setEscribiendo] = useState(false)

  // Rota la modalidad solo en reposo: nadie escribiendo ni entrando
  useEffect(() => {
    if (escribiendo || ocupado || paso.tipo === 'dentro') return
    const t = window.setInterval(() => setModalidad((m) => (m + 1) % MODALIDADES.length), ROTACION_MS)
    return () => window.clearInterval(t)
  }, [escribiendo, ocupado, paso.tipo])

  // El error se ve unos segundos y el lector vuelve a reposo
  const [conError, setConError] = useState(false)
  useEffect(() => {
    if (!errores) return
    setConError(true)
    const t = window.setTimeout(() => setConError(false), 2200)
    return () => window.clearTimeout(t)
  }, [errores])

  /** Muestra el "coincide" y abre la sesión después: entrar() redirige de inmediato. */
  function llegar(perfil: Perfil) {
    setPaso({ tipo: 'dentro' })
    const sinMovimiento = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    window.setTimeout(() => {
      entrar(perfil)
      ir('/')
    }, sinMovimiento ? 0 : CONFIRMACION_MS)
  }

  async function intentar(accion: () => Promise<void>) {
    setError('')
    setOcupado(true)
    try {
      await accion()
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'Ocurrió un error inesperado')
      setErrores((n) => n + 1)
      // Se venció el tiempo del código: de vuelta a la contraseña
      if (e instanceof ErrorApi && e.estado === 401 && paso.tipo !== 'contrasena' && /venci/i.test(e.message)) {
        setPaso({ tipo: 'contrasena' })
      }
    } finally {
      setOcupado(false)
    }
  }

  /** Lo que sigue después de la contraseña (o de cambiar la temporal). */
  async function seguir(r: RespuestaLogin) {
    if ('perfil' in r) {
      llegar(r.perfil)
    } else if ('requiere_cambio_contrasena' in r) {
      setPaso({ tipo: 'cambio' })
    } else if (r.requiere_alta_totp) {
      const alta = await cuentas.altaTotp()
      // El QR se dibuja aquí, en el navegador: el secreto no sale a ningún servicio externo
      setPaso({ tipo: 'alta', ...alta, qr: await QRCode.toDataURL(alta.uri, { margin: 1, width: 360 }) })
    } else {
      setPaso({ tipo: 'codigo' })
    }
  }

  function enviarContrasena(ev: FormEvent) {
    ev.preventDefault()
    void intentar(async () => {
      const r = await cuentas.login(numero.trim(), contrasena)
      setContrasena('')
      await seguir(r)
    })
  }

  function enviarCambio(ev: FormEvent) {
    ev.preventDefault()
    if (nueva !== repetida) {
      setError('Las contraseñas no coinciden')
      return
    }
    void intentar(async () => {
      const r = await cuentas.cambiarTemporal(nueva)
      setNueva('')
      setRepetida('')
      await seguir(r)
    })
  }

  function enviarCodigo(ev: FormEvent) {
    ev.preventDefault()
    void intentar(async () => {
      const r = await cuentas.verificarTotp(codigo.trim())
      llegar(r.perfil)
    })
  }

  const estado: EstadoEscaner = paso.tipo === 'dentro' ? 'coincide' : ocupado ? 'leyendo' : conError ? 'no_coincide' : 'reposo'
  // El login no lee biometría: el texto dice lo que de verdad se está comprobando
  const texto = {
    reposo: PASO_TEXTO[paso.tipo],
    leyendo: paso.tipo === 'contrasena' || paso.tipo === 'cambio' ? 'Verificando contraseña…' : 'Verificando código…',
    coincide: 'Acceso verificado',
    no_coincide: 'No se pudo verificar',
  }[estado]

  return (
    <div className="flex min-h-screen flex-col bg-anden text-tinta">
      <AvisoPruebas />
      <div className="grid flex-1 lg:grid-cols-[5fr_6fr]">
        <PanelTunel />
        <main className="flex items-center justify-center px-4 py-10">
          <section className="w-full max-w-md rounded-tarjeta border border-riel bg-placa p-6 sm:p-8"
            onFocus={(e) => setEscribiendo(e.target instanceof HTMLInputElement)}
            onBlur={() => setEscribiendo(false)}>
            <div className="mb-6 lg:hidden"><Marca /></div>
            <EscanerBiometrico key={MODALIDADES[modalidad]} modalidad={MODALIDADES[modalidad]} estado={estado}
              texto={texto} className="escaner--entra mx-auto max-w-[220px]" />
            <h1 key={paso.tipo} className="aparecer mt-6 mb-5 text-2xl font-extrabold">{TITULO[paso.tipo]}</h1>
            {error && <Aviso>{error}</Aviso>}

        {paso.tipo === 'contrasena' && (
          <form onSubmit={enviarContrasena}>
            <Campo etiqueta="Número de empleado" name="numero" autoComplete="username" required value={numero}
              onChange={(e) => setNumero(e.target.value)} />
            <Campo etiqueta="Contraseña" name="contrasena" type="password" autoComplete="current-password" required
              value={contrasena} onChange={(e) => setContrasena(e.target.value)} />
            <Boton ocupado={ocupado}>{ocupado ? 'Entrando…' : 'Entrar'}</Boton>
            <p className="mt-4 text-center text-sm text-tinta-2">
              ¿Primera vez? <Link to="/registro" className="font-semibold text-tinta underline underline-offset-3">Regístrate</Link>
            </p>
          </form>
        )}

        {paso.tipo === 'cambio' && (
          <form onSubmit={enviarCambio}>
            <Aviso tipo="info">
              Entraste con una contraseña temporal. Elige la tuya: el administrador no la conocerá.
            </Aviso>
            <Campo etiqueta="Contraseña nueva" name="nueva" type="password" required value={nueva}
              onChange={(e) => setNueva(e.target.value)} autoComplete="new-password" ayuda="Mínimo 10 caracteres" />
            <Campo etiqueta="Repítela" name="repetida" type="password" required value={repetida}
              onChange={(e) => setRepetida(e.target.value)} autoComplete="new-password" />
            <Boton ocupado={ocupado} disabled={!nueva}>Guardar y continuar</Boton>
          </form>
        )}

        {paso.tipo === 'alta' && (
          <form onSubmit={enviarCodigo}>
            <Aviso tipo="info">
              Como personal de LLAVE METRO necesitas un segundo factor. Escanea el código con tu app autenticadora
              (Microsoft Authenticator, Google Authenticator, FreeOTP) y escribe el código de 6 dígitos que te muestre.
            </Aviso>
            <img src={paso.qr} alt="Código QR para la app autenticadora" className="mx-auto mb-3 w-48 rounded-control border border-riel" />
            <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-tinta-2">¿No puedes escanear? Escribe esta clave</p>
            <p className="mb-2 select-all break-all rounded-control bg-anden p-2 font-mono text-sm">
              {paso.secreto.match(/.{1,4}/g)?.join(' ')}
            </p>
            <a href={paso.uri} className="mb-4 block text-xs text-tinta-2 underline">
              Abrir en la app autenticadora de este equipo
            </a>
            <CampoCodigo valor={codigo} cambiar={setCodigo} />
            <Boton ocupado={ocupado} disabled={codigo.length !== 6}>Confirmar y entrar</Boton>
          </form>
        )}

        {paso.tipo === 'codigo' && (
          <form onSubmit={enviarCodigo}>
            <p className="mb-4 text-sm text-tinta-2">Escribe el código de 6 dígitos de tu app autenticadora.</p>
            <CampoCodigo valor={codigo} cambiar={setCodigo} />
            <Boton ocupado={ocupado} disabled={codigo.length !== 6}>Entrar</Boton>
          </form>
        )}

        {paso.tipo === 'dentro' && (
          <p className="aparecer text-sm text-tinta-2" role="status">Abriendo tu sesión…</p>
        )}
          </section>
        </main>
      </div>
    </div>
  )
}

/** Panel de marca: vías que se trazan una vez al cargar. Decorativo, oculto para lectores de pantalla. */
function PanelTunel() {
  const vias = [
    'M-20 380 C 120 380 160 260 300 260 S 480 140 620 140',
    'M-20 440 C 140 440 200 340 340 340 S 520 300 620 300',
    'M-20 300 C 100 300 140 180 260 180 S 440 60 620 60',
  ]
  return (
    <aside className="panel-tunel relative hidden overflow-hidden p-10 text-white lg:flex lg:flex-col lg:justify-between">
      <Marca claro />
      <svg aria-hidden viewBox="0 0 600 480" className="absolute inset-x-0 top-1/2 w-full -translate-y-1/2 opacity-90" fill="none">
        {vias.map((d, i) => (
          <path key={d} d={d} pathLength={1} className="panel-tunel__via" stroke={i === 0 ? 'var(--color-marca)' : '#3a4966'}
            strokeWidth={i === 0 ? 8 : 5} strokeLinecap="round" style={{ animationDelay: `${i * 0.18}s` }} />
        ))}
        <circle cx="300" cy="260" r="11" fill="var(--color-tunel)" stroke="var(--color-marca)" strokeWidth="6" />
      </svg>
      <div className="relative max-w-sm">
        <h2 className="text-4xl leading-tight font-extrabold">Tu firma electrónica, en persona.</h2>
        <p className="mt-3 text-sm text-white/70">
          Te registras, un verificador confirma tu identidad y en la ventanilla generas tu llave con tu propia
          contraseña. Nadie más la conoce.
        </p>
      </div>
    </aside>
  )
}

function CampoCodigo({ valor, cambiar }: { valor: string; cambiar: (v: string) => void }) {
  return (
    <Campo etiqueta="Código" name="codigo" inputMode="numeric" autoComplete="one-time-code" maxLength={6}
      required autoFocus value={valor} onChange={(e) => cambiar(e.target.value.replace(/\D/g, ''))} />
  )
}
