import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useSesion } from '../sesion'

export function Marco({ children, ancho = 'max-w-md' }: { children: ReactNode; ancho?: string }) {
  const { perfil, salir } = useSesion()
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-900">
        Entorno de PRUEBAS: certificados de laboratorio, sin validez jurídica.
      </div>
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
          <Link to="/" className="text-lg font-semibold tracking-tight">
            LLAVE METRO
          </Link>
          {perfil && (
            <div className="flex items-center gap-4 text-sm">
              <span className="text-slate-600">
                {perfil.nombre_completo || perfil.numero_empleado} · #{perfil.numero_empleado}
              </span>
              <button onClick={() => void salir()} className="text-slate-700 underline hover:text-slate-900">
                Salir
              </button>
            </div>
          )}
        </div>
      </header>
      <main className={`mx-auto ${ancho} px-4 py-10`}>{children}</main>
    </div>
  )
}

export function Tarjeta({ titulo, children }: { titulo?: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      {titulo && <h2 className="mb-4 text-lg font-semibold">{titulo}</h2>}
      {children}
    </section>
  )
}

type PropsCampo = InputHTMLAttributes<HTMLInputElement> & { etiqueta: string; errores?: string[]; ayuda?: string }

export function Campo({ etiqueta, errores, ayuda, id, ...resto }: PropsCampo) {
  const idCampo = id ?? resto.name
  return (
    <div className="mb-4">
      <label htmlFor={idCampo} className="mb-1 block text-sm font-medium text-slate-700">
        {etiqueta}
      </label>
      <input
        id={idCampo}
        className={`w-full rounded-md border px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-slate-400 ${
          errores?.length ? 'border-red-400' : 'border-slate-300'
        }`}
        aria-invalid={errores?.length ? true : undefined}
        {...resto}
      />
      {ayuda && !errores?.length && <p className="mt-1 text-xs text-slate-500">{ayuda}</p>}
      {errores?.map((e) => (
        <p key={e} className="mt-1 text-xs text-red-700">
          {e}
        </p>
      ))}
    </div>
  )
}

export function Boton({ children, className = '', ...resto }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={`w-full rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50 ${className}`}
      {...resto}
    >
      {children}
    </button>
  )
}

export function Aviso({ tipo = 'error', children }: { tipo?: 'error' | 'ok' | 'info'; children: ReactNode }) {
  const color = {
    error: 'border-red-200 bg-red-50 text-red-800',
    ok: 'border-green-200 bg-green-50 text-green-800',
    info: 'border-slate-200 bg-slate-50 text-slate-700',
  }[tipo]
  return (
    <div role={tipo === 'error' ? 'alert' : 'status'} className={`mb-4 rounded-md border px-3 py-2 text-sm ${color}`}>
      {children}
    </div>
  )
}
