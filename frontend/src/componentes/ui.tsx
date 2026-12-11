import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { Link, NavLink } from 'react-router-dom'
import type { Rol } from '../api/cuentas'
import { useSesion } from '../sesion'

/** Navegación por rol. Solo esconde enlaces: quien decide el acceso es el servidor. */
const SECCIONES: { a: string; texto: string; roles: Rol[] }[] = [
  { a: '/expedientes', texto: 'Expedientes', roles: ['VERIFICADOR', 'APROBADOR', 'AUDITOR'] },
  { a: '/ventanilla', texto: 'Ventanilla', roles: ['OFICIAL_EMISION'] },
  { a: '/personal', texto: 'Personal', roles: ['ADMIN'] },
  { a: '/bitacora', texto: 'Bitácora', roles: ['AUDITOR'] },
]

export function Marca({ claro = false }: { claro?: boolean }) {
  return (
    <span className={`flex items-center gap-2 font-display text-base font-extrabold tracking-[0.08em] ${claro ? 'text-white' : ''}`}
      style={{ fontStretch: '80%' }}>
      <span aria-hidden className="size-6 rounded-full border-[5px] border-marca bg-placa" />
      LLAVE METRO
    </span>
  )
}

export function AvisoPruebas() {
  return (
    <div className="bg-alerta-fondo px-4 py-1.5 text-center text-xs text-alerta">
      Entorno de PRUEBAS: certificados de laboratorio, sin validez jurídica.
    </div>
  )
}

export function Marco({ children, ancho = 'max-w-md' }: { children: ReactNode; ancho?: string }) {
  const { perfil, salir } = useSesion()
  const secciones = perfil?.mfa ? SECCIONES.filter((s) => s.roles.some((r) => perfil.roles.includes(r))) : []
  const enlace = ({ isActive }: { isActive: boolean }) =>
    `border-b-2 pb-0.5 transition-colors ${isActive ? 'border-marca text-tinta' : 'border-transparent text-tinta-2 hover:text-tinta'}`

  return (
    <div className="min-h-screen bg-anden text-tinta">
      <AvisoPruebas />
      <header className="border-b border-riel bg-placa">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3">
          <Link to="/" aria-label="LLAVE METRO, inicio"><Marca /></Link>
          {perfil && (
            <nav className="flex flex-1 flex-wrap items-center gap-x-5 gap-y-1 text-sm">
              <NavLink to="/" end className={enlace}>Inicio</NavLink>
              {secciones.map((s) => (
                <NavLink key={s.a} to={s.a} className={enlace}>{s.texto}</NavLink>
              ))}
            </nav>
          )}
          {perfil && (
            <div className="flex items-center gap-3 text-sm">
              <span className="text-tinta-2">
                {perfil.nombre_completo || perfil.numero_empleado}
                <span className="ml-1 font-mono text-xs">#{perfil.numero_empleado}</span>
              </span>
              <Boton variante="secundario" tamano="chico" onClick={() => void salir()}>Salir</Boton>
            </div>
          )}
        </div>
        <div className="h-1 bg-marca" />
      </header>
      <main className={`mx-auto ${ancho} px-4 py-10`}>{children}</main>
    </div>
  )
}

export function EncabezadoPagina({ titulo, detalle, children }: { titulo: string; detalle?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-3xl font-extrabold leading-tight">{titulo}</h1>
        {detalle && <p className="mt-1 text-sm text-tinta-2">{detalle}</p>}
      </div>
      {children}
    </div>
  )
}

export function Tarjeta({ titulo, children, className = '' }: { titulo?: string; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-tarjeta border border-riel bg-placa p-6 ${className}`}>
      {titulo && <h2 className="mb-4 text-xl font-bold">{titulo}</h2>}
      {children}
    </section>
  )
}

type PropsCampo = InputHTMLAttributes<HTMLInputElement> & { etiqueta: string; errores?: string[]; ayuda?: string }

export function Campo({ etiqueta, errores, ayuda, id, className = '', ...resto }: PropsCampo) {
  const idCampo = id ?? resto.name
  const conError = !!errores?.length
  const idAyuda = `${idCampo}-ayuda`
  return (
    <div className="mb-4">
      <label htmlFor={idCampo} className="mb-1 block text-sm font-semibold text-tinta">
        {etiqueta}
      </label>
      <input
        id={idCampo}
        className={`w-full rounded-control border bg-anden px-3 py-2.5 text-sm text-tinta outline-none transition
          focus:border-marca focus:bg-placa focus:ring-3 focus:ring-marca/20
          ${conError ? 'border-error' : 'border-riel'} ${className}`}
        aria-invalid={conError || undefined}
        aria-describedby={ayuda || conError ? idAyuda : undefined}
        {...resto}
      />
      <div id={idAyuda}>
        {ayuda && !conError && <p className="mt-1 text-xs text-tinta-2">{ayuda}</p>}
        {errores?.map((e) => (
          <p key={e} className="mt-1 text-xs text-error">{e}</p>
        ))}
      </div>
    </div>
  )
}

type Variante = 'primario' | 'secundario' | 'peligro' | 'fantasma'

const VARIANTE: Record<Variante, string> = {
  primario: 'bg-marca text-white hover:bg-marca-oscura',
  secundario: 'border border-riel bg-placa text-tinta hover:border-tinta-2',
  peligro: 'bg-error text-white hover:brightness-90',
  fantasma: 'text-tinta underline underline-offset-3 hover:text-marca-oscura',
}

type PropsBoton = ButtonHTMLAttributes<HTMLButtonElement> & {
  variante?: Variante
  tamano?: 'normal' | 'chico'
  /** Ocupa todo el ancho. Por defecto sí para primario (formularios), no para el resto. */
  completo?: boolean
  ocupado?: boolean
}

export function Boton({ children, className = '', variante = 'primario', tamano = 'normal', completo, ocupado, disabled, ...resto }: PropsBoton) {
  const ancho = completo ?? variante === 'primario'
  const medida = variante === 'fantasma' ? 'px-1 py-1' : tamano === 'chico' ? 'px-3 py-1.5' : 'px-4 py-2.5'
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-control text-sm font-semibold transition
        active:translate-y-px disabled:cursor-not-allowed disabled:opacity-50
        ${VARIANTE[variante]} ${medida} ${ancho ? 'w-full' : ''} ${className}`}
      disabled={disabled || ocupado}
      aria-busy={ocupado || undefined}
      {...resto}
    >
      {ocupado && <span aria-hidden className="size-3.5 animate-spin rounded-full border-2 border-current border-r-transparent" />}
      {children}
    </button>
  )
}

export function Aviso({ tipo = 'error', children }: { tipo?: 'error' | 'ok' | 'info' | 'alerta'; children: ReactNode }) {
  const color = {
    error: 'border-error bg-error-fondo text-error',
    ok: 'border-ok bg-ok-fondo text-ok',
    info: 'border-info bg-info-fondo text-info',
    alerta: 'border-alerta bg-alerta-fondo text-alerta',
  }[tipo]
  return (
    <div role={tipo === 'error' ? 'alert' : 'status'}
      className={`aparecer mb-4 rounded-r-control border-l-4 px-3 py-2 text-sm ${color}`}>
      {children}
    </div>
  )
}

/** Pares etiqueta/valor (Mi cuenta, ventanilla, comprobantes). */
export function Datos({ filas }: { filas: [string, ReactNode, 'mono'?][] }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
      {filas.map(([k, v, estilo]) => (
        <div key={k} className="contents">
          <dt className="text-tinta-2">{k}</dt>
          <dd className={`min-w-0 break-words ${estilo === 'mono' ? 'font-mono text-xs leading-5' : ''}`}>{v}</dd>
        </div>
      ))}
    </dl>
  )
}
