import { Fragment, useCallback, useEffect, useState, type FormEvent } from 'react'
import { auditoria, type Filtros, type Registro } from '../api/auditoria'
import { ErrorApi } from '../api/cliente'
import { Aviso, Marco, Tarjeta } from '../componentes/ui'

/** Solo lectura, para el AUDITOR. La bitácora está encadenada por hashes: "Verificar" detecta cualquier alteración. */
export function Bitacora() {
  const [filtros, setFiltros] = useState<Filtros>({})
  const [borrador, setBorrador] = useState<Filtros>({})
  const [pagina, setPagina] = useState(1)
  const [datos, setDatos] = useState<{ count: number; next: string | null; results: Registro[] } | null>(null)
  const [abierto, setAbierto] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [integridad, setIntegridad] = useState<{ tipo: 'ok' | 'error' | 'info'; texto: string } | null>(null)

  const cargar = useCallback(() => {
    setError('')
    auditoria.registros(filtros, pagina).then(setDatos)
      .catch((e: unknown) => setError(e instanceof ErrorApi ? e.message : 'No se pudo consultar'))
  }, [filtros, pagina])
  useEffect(cargar, [cargar])

  function buscar(ev: FormEvent) {
    ev.preventDefault()
    setPagina(1)
    setFiltros(borrador)
  }

  async function verificar() {
    setIntegridad({ tipo: 'info', texto: 'Recorriendo toda la cadena…' })
    try {
      const r = await auditoria.verificar()
      setIntegridad(r.ok
        ? { tipo: 'ok', texto: `✔ Íntegra: ${r.total} registros, ninguno alterado, borrado ni insertado.` }
        : { tipo: 'error', texto: `✖ Registro #${r.registro}: ${r.motivo}. Avisa a Seguridad de la Información.` })
    } catch (e) {
      setIntegridad({ tipo: 'error', texto: e instanceof ErrorApi ? e.message : 'No se pudo verificar' })
    }
  }

  const campo = (k: keyof Filtros, etiqueta: string, tipo = 'text') => (
    <input type={tipo} placeholder={etiqueta} aria-label={etiqueta} value={borrador[k] ?? ''}
      onChange={(e) => setBorrador({ ...borrador, [k]: e.target.value })}
      className="rounded-control border border-riel px-2 py-1.5 text-sm" />
  )

  return (
    <Marco ancho="max-w-6xl">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Bitácora</h1>
        <button onClick={() => void verificar()} className="rounded-control bg-marca font-semibold hover:bg-marca-oscura px-3 py-2 text-sm text-white">
          Verificar integridad
        </button>
      </div>
      {integridad && <Aviso tipo={integridad.tipo}>{integridad.texto}</Aviso>}
      <Tarjeta>
        <form onSubmit={buscar} className="mb-4 flex flex-wrap gap-2">
          {campo('accion', 'Acción (p. ej. certificado.)')}
          {campo('actor', 'Actor (p. ej. 10002)')}
          {campo('objeto_id', 'Id del objeto')}
          {campo('desde', 'Desde', 'date')}
          {campo('hasta', 'Hasta', 'date')}
          <button className="rounded-control bg-marca font-semibold hover:bg-marca-oscura px-3 py-1.5 text-sm text-white">Filtrar</button>
        </form>
        {error && <Aviso>{error}</Aviso>}
        {datos && (
          <>
            <p className="mb-2 text-xs text-tinta-2">{datos.count} registros</p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-riel text-xs uppercase text-tinta-2">
                  <tr><th className="py-2 pr-3">#</th><th className="py-2 pr-3">Momento</th><th className="py-2 pr-3">Acción</th>
                    <th className="py-2 pr-3">Actor</th><th className="py-2 pr-3">Objeto</th><th className="py-2">IP</th></tr>
                </thead>
                <tbody>
                  {datos.results.map((r) => (
                    <Fragment key={r.id}>
                      <tr className="cursor-pointer border-b border-riel hover:bg-anden"
                        onClick={() => setAbierto(abierto === r.id ? null : r.id)}>
                        <td className="py-2 pr-3 font-mono text-xs">{r.id}</td>
                        <td className="py-2 pr-3 whitespace-nowrap">{new Date(r.momento).toLocaleString('es-MX')}</td>
                        <td className="py-2 pr-3 font-mono text-xs">{r.accion}</td>
                        <td className="py-2 pr-3">{r.actor}</td>
                        <td className="py-2 pr-3 text-xs">{r.objeto_tipo} {r.objeto_id.slice(0, 8)}</td>
                        <td className="py-2 text-xs">{r.ip ?? '—'}</td>
                      </tr>
                      {abierto === r.id && (
                        <tr>
                          <td colSpan={6} className="bg-anden p-3">
                            <pre className="whitespace-pre-wrap break-all text-xs">{JSON.stringify(r.datos, null, 2)}</pre>
                            <p className="mt-1 break-all font-mono text-[10px] text-tinta-2">hash {r.hash}</p>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex justify-between text-sm">
              <button disabled={pagina === 1} onClick={() => setPagina(pagina - 1)} className="underline disabled:opacity-40">← Más recientes</button>
              <span className="text-tinta-2">Página {pagina}</span>
              <button disabled={!datos.next} onClick={() => setPagina(pagina + 1)} className="underline disabled:opacity-40">Más antiguos →</button>
            </div>
          </>
        )}
      </Tarjeta>
    </Marco>
  )
}
