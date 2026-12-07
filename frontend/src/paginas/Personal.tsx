import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { cuentas, ROLES_PERSONAL, type Cuenta, type Rol } from '../api/cuentas'
import { Aviso, Marco, Tarjeta } from '../componentes/ui'
import { useSesion } from '../sesion'

/** Solo ADMIN con sesión TOTP. El servidor repite todas las reglas: aquí solo se muestran. */
export function Personal() {
  const { perfil } = useSesion()
  const [q, setQ] = useState('')
  const [lista, setLista] = useState<Cuenta[]>([])
  const [descripciones, setDescripciones] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState<{ tipo: 'ok' | 'error'; texto: string } | null>(null)

  const buscar = useCallback(async (texto: string) => {
    try {
      const r = await cuentas.personal(texto)
      setLista(r.cuentas)
      setDescripciones(r.roles_disponibles)
    } catch (e) {
      setAviso({ tipo: 'error', texto: e instanceof ErrorApi ? e.message : 'No se pudo consultar' })
    }
  }, [])

  useEffect(() => {
    void buscar('')
  }, [buscar])

  async function alternar(c: Cuenta, rol: Rol) {
    const personal: Rol[] = c.roles.filter((r) => r !== 'TITULAR')
    const nuevos = personal.includes(rol) ? personal.filter((r) => r !== rol) : [...personal, rol]
    setAviso(null)
    try {
      const actualizada = await cuentas.ponerRoles(c.numero_empleado, nuevos)
      setLista((l) => l.map((x) => (x.id === actualizada.id ? actualizada : x)))
      setAviso({ tipo: 'ok', texto: `Roles de ${c.numero_empleado}: ${actualizada.roles.join(', ') || 'ninguno'}` })
    } catch (e) {
      setAviso({ tipo: 'error', texto: e instanceof ErrorApi ? e.message : 'No se pudo cambiar' })
    }
  }

  function enviar(ev: FormEvent) {
    ev.preventDefault()
    void buscar(q.trim())
  }

  return (
    <Marco ancho="max-w-5xl">
      <h1 className="mb-6 text-2xl font-semibold">Personal y roles</h1>
      <Tarjeta>
        <form onSubmit={enviar} className="mb-4 flex gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Número, nombre o correo"
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm" />
          <button className="rounded-md bg-slate-900 px-4 py-2 text-sm text-white">Buscar</button>
        </form>
        {aviso && <Aviso tipo={aviso.tipo}>{aviso.texto}</Aviso>}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2 pr-4">Número</th>
                <th className="py-2 pr-4">Nombre</th>
                {ROLES_PERSONAL.map((r) => (
                  <th key={r} className="py-2 pr-4" title={descripciones[r]}>{r}</th>
                ))}
                <th className="py-2">TOTP</th>
              </tr>
            </thead>
            <tbody>
              {lista.map((c) => {
                const propia = c.numero_empleado === perfil?.numero_empleado
                return (
                  <tr key={c.id} className="border-b border-slate-100">
                    <td className="py-2 pr-4 font-mono">{c.numero_empleado}</td>
                    <td className="py-2 pr-4">
                      {c.nombre_completo || '—'}
                      {c.bloqueada && <span className="ml-2 text-xs text-red-700">bloqueada</span>}
                    </td>
                    {ROLES_PERSONAL.map((r) => (
                      <td key={r} className="py-2 pr-4">
                        <input type="checkbox" checked={c.roles.includes(r)} disabled={propia || !c.activo}
                          title={propia ? 'No puedes cambiar tus propios roles' : descripciones[r]}
                          onChange={() => void alternar(c, r)} aria-label={`${r} para ${c.numero_empleado}`} />
                      </td>
                    ))}
                    <td className="py-2">{c.totp ? '✔' : '—'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {lista.length === 0 && <p className="py-4 text-sm text-slate-500">Sin resultados.</p>}
        </div>
      </Tarjeta>
    </Marco>
  )
}
