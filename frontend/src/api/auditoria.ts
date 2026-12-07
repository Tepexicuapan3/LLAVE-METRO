import { pedir } from './cliente'

export type Registro = {
  id: number
  momento: string
  actor: string
  accion: string
  objeto_tipo: string
  objeto_id: string
  datos: Record<string, unknown>
  ip: string | null
  hash: string
}

export type Filtros = { accion?: string; actor?: string; objeto_id?: string; desde?: string; hasta?: string }

export const auditoria = {
  registros: (f: Filtros, pagina = 1) => {
    const q = new URLSearchParams({ ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), page: String(pagina) })
    return pedir<{ count: number; next: string | null; previous: string | null; results: Registro[] }>(
      'GET', `/api/auditoria/registros/?${q}`)
  },
  verificar: () =>
    pedir<{ ok: boolean; total: number; registro?: number; motivo?: string; ultimo_hash?: string }>(
      'GET', '/api/auditoria/verificar/'),
  aviso: () => pedir<{ version: string; texto: string }>('GET', '/api/cuentas/aviso/'),
}
