import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { cuentas, ROLES_PERSONAL, type AccionCuenta, type Cuenta, type Rol } from '../api/cuentas'
import { Aviso, Marco, Tarjeta } from '../componentes/ui'
import { useSesion } from '../sesion'

/** Solo ADMIN con sesión TOTP. El servidor repite todas las reglas: aquí solo se muestran. */
export function Personal() {
  const { perfil } = useSesion()
  const [q, setQ] = useState('')
  const [lista, setLista] = useState<Cuenta[]>([])
  const [descripciones, setDescripciones] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState<{ tipo: 'ok' | 'error'; texto: string } | null>(null)
  const [temporal, setTemporal] = useState<{ numero: string; contrasena: string; vence: string } | null>(null)

  async function accion(c: Cuenta, a: AccionCuenta) {
    const confirmar: Partial<Record<AccionCuenta, string>> = {
      'restablecer-contrasena': `¿Restablecer la contraseña de ${c.numero_empleado}? Sus sesiones abiertas se cierran.`,
      'restablecer-totp': `¿Borrar el segundo factor de ${c.numero_empleado}? Lo dará de alta en su próximo ingreso.`,
      desactivar: `¿Desactivar la cuenta de ${c.numero_empleado}? No podrá entrar (su certificado NO se revoca).`,
    }
    if (confirmar[a] && !window.confirm(confirmar[a])) return
    setAviso(null)
    setTemporal(null)
    try {
      const r = await cuentas.accionCuenta(c.numero_empleado, a)
      setLista((l) => l.map((x) => (x.id === r.id ? r : x)))
      if (r.temporal) setTemporal({ numero: c.numero_empleado, contrasena: r.temporal, vence: r.vence ?? '' })
      else setAviso({ tipo: 'ok', texto: `Listo: ${a.replace('-', ' ')} para ${c.numero_empleado}` })
    } catch (e) {
      setAviso({ tipo: 'error', texto: e instanceof ErrorApi ? e.message : 'No se pudo completar' })
    }
  }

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
            className="flex-1 rounded-control border border-riel px-3 py-2 text-sm" />
          <button className="rounded-control bg-marca font-semibold hover:bg-marca-oscura px-4 py-2 text-sm text-white">Buscar</button>
        </form>
        {aviso && <Aviso tipo={aviso.tipo}>{aviso.texto}</Aviso>}
        {temporal && (
          <div className="mb-4 rounded-control border-2 border-alerta/40 bg-alerta-fondo p-4 text-sm">
            <p className="font-medium">Contraseña temporal de {temporal.numero} — se muestra UNA sola vez</p>
            <p className="my-2 select-all font-mono text-lg tracking-wider">{temporal.contrasena}</p>
            <p className="text-tinta-2">
              Entrégala en persona. Vence el {new Date(temporal.vence).toLocaleString('es-MX')} y deberá cambiarla al
              entrar. No la envíes por correo ni por chat.
            </p>
            <button onClick={() => setTemporal(null)} className="mt-2 underline">Ya la entregué, ocultar</button>
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-riel text-xs uppercase text-tinta-2">
              <tr>
                <th className="py-2 pr-4">Número</th>
                <th className="py-2 pr-4">Nombre</th>
                {ROLES_PERSONAL.map((r) => (
                  <th key={r} className="py-2 pr-4" title={descripciones[r]}>{r}</th>
                ))}
                <th className="py-2 pr-4">TOTP</th>
                <th className="py-2">Acceso</th>
              </tr>
            </thead>
            <tbody>
              {lista.map((c) => {
                const propia = c.numero_empleado === perfil?.numero_empleado
                return (
                  <tr key={c.id} className="border-b border-riel">
                    <td className="py-2 pr-4 font-mono">{c.numero_empleado}</td>
                    <td className="py-2 pr-4">
                      {c.nombre_completo || '—'}
                      {c.bloqueada && <span className="ml-2 text-xs text-error">bloqueada</span>}
                    </td>
                    {ROLES_PERSONAL.map((r) => (
                      <td key={r} className="py-2 pr-4">
                        <input type="checkbox" checked={c.roles.includes(r)} disabled={propia || !c.activo}
                          title={propia ? 'No puedes cambiar tus propios roles' : descripciones[r]}
                          onChange={() => void alternar(c, r)} aria-label={`${r} para ${c.numero_empleado}`} />
                      </td>
                    ))}
                    <td className="py-2 pr-4">{c.totp ? '✔' : '—'}</td>
                    <td className="py-2">
                      {propia ? <span className="text-xs text-tinta-2">tu cuenta</span> : (
                        <select value="" aria-label={`Acceso de ${c.numero_empleado}`}
                          onChange={(e) => e.target.value && void accion(c, e.target.value as AccionCuenta)}
                          className="rounded-control border border-riel px-1 py-1 text-xs">
                          <option value="">{!c.activo ? 'Desactivada' : c.bloqueada ? 'Bloqueada' : c.contrasena_temporal ? 'Temporal pendiente' : 'Acciones…'}</option>
                          <option value="restablecer-contrasena">Restablecer contraseña</option>
                          {c.roles.some((r) => r !== 'TITULAR') && <option value="restablecer-totp">Restablecer TOTP</option>}
                          {c.bloqueada && <option value="desbloquear">Desbloquear</option>}
                          {c.activo ? <option value="desactivar">Desactivar cuenta</option> : <option value="activar">Reactivar cuenta</option>}
                        </select>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {lista.length === 0 && <p className="py-4 text-sm text-tinta-2">Sin resultados.</p>}
        </div>
      </Tarjeta>
    </Marco>
  )
}
