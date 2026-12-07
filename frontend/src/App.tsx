import { useEffect, useState } from 'react'
import { consultarSalud, type Salud } from './api/salud'

type Estado = { tipo: 'cargando' } | { tipo: 'listo'; salud: Salud } | { tipo: 'error'; mensaje: string }

export function App() {
  const [estado, setEstado] = useState<Estado>({ tipo: 'cargando' })

  useEffect(() => {
    consultarSalud()
      .then((salud) => setEstado({ tipo: 'listo', salud }))
      .catch((e: unknown) =>
        setEstado({ tipo: 'error', mensaje: e instanceof Error ? e.message : 'No se pudo consultar el backend' }),
      )
  }, [])

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-900">
        Entorno de PRUEBAS: certificados de laboratorio, sin validez jurídica.
      </div>
      <main className="mx-auto max-w-2xl px-4 py-12">
        <h1 className="text-3xl font-semibold tracking-tight">LLAVE METRO</h1>
        <p className="mt-2 text-slate-600">
          Trámite de firma electrónica del STC: genera tu llave en este equipo y obtén tu certificado para firmar en
          SIFE.
        </p>
        <section className="mt-8 rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-sm font-medium uppercase tracking-wide text-slate-500">Estado del sistema</h2>
          <EstadoSistema estado={estado} />
        </section>
      </main>
    </div>
  )
}

function EstadoSistema({ estado }: { estado: Estado }) {
  if (estado.tipo === 'cargando') return <p className="mt-3 text-slate-500">Consultando…</p>
  if (estado.tipo === 'error') {
    return (
      <p className="mt-3 text-red-700">
        Backend no disponible: {estado.mensaje}. ¿Está corriendo <code>manage.py runserver 8500</code>?
      </p>
    )
  }
  const { salud } = estado
  const ok = salud.estado === 'ok'
  return (
    <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
      <dt className="text-slate-500">Backend</dt>
      <dd className={ok ? 'text-green-700' : 'text-red-700'}>{ok ? 'OK' : 'Degradado'}</dd>
      <dt className="text-slate-500">Base de datos</dt>
      <dd className={salud.base === 'ok' ? 'text-green-700' : 'text-red-700'}>{salud.base}</dd>
      <dt className="text-slate-500">Entorno</dt>
      <dd>{salud.entorno}</dd>
      <dt className="text-slate-500">Versión</dt>
      <dd>{salud.version}</dd>
    </dl>
  )
}
