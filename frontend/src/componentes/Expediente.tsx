import type { EstadoExpediente, Evento } from '../api/expedientes'
import { TEXTO_ACCION } from '../api/expedientes'

const COLOR: Record<EstadoExpediente, string> = {
  REGISTRADO: 'bg-slate-100 text-slate-700',
  EN_REVISION: 'bg-blue-100 text-blue-800',
  PENDIENTE_DE_CORRECCION: 'bg-amber-100 text-amber-900',
  IDENTIDAD_VALIDADA: 'bg-indigo-100 text-indigo-800',
  APROBADO: 'bg-green-100 text-green-800',
  RECHAZADO: 'bg-red-100 text-red-800',
  CERTIFICADO_EMITIDO: 'bg-green-200 text-green-900',
  CERTIFICADO_REVOCADO: 'bg-red-200 text-red-900',
}

export function Insignia({ estado, texto }: { estado: EstadoExpediente; texto: string }) {
  return <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${COLOR[estado]}`}>{texto}</span>
}

export function LineaDeTiempo({ eventos }: { eventos: Evento[] }) {
  return (
    <ol className="space-y-3 border-l border-slate-200 pl-4">
      {eventos.map((ev, i) => (
        <li key={`${ev.momento}-${i}`} className="relative text-sm">
          <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-slate-400" />
          <p className="font-medium">{TEXTO_ACCION[ev.accion] ?? ev.accion}</p>
          <p className="text-xs text-slate-500">
            {new Date(ev.momento).toLocaleString('es-MX')} · {ev.actor}
          </p>
          {ev.motivo && <p className="mt-1 text-slate-700">“{ev.motivo}”</p>}
        </li>
      ))}
    </ol>
  )
}
