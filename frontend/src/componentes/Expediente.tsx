import type { EstadoExpediente, Evento } from '../api/expedientes'
import { TEXTO_ACCION } from '../api/expedientes'

/** Color del punto por estado. El texto siempre acompaña: el color nunca es la única señal. */
const PUNTO: Record<EstadoExpediente, string> = {
  REGISTRADO: 'bg-tinta-2',
  EN_REVISION: 'bg-info',
  PENDIENTE_DE_CORRECCION: 'bg-alerta',
  IDENTIDAD_VALIDADA: 'bg-marca',
  APROBADO: 'bg-ok',
  RECHAZADO: 'bg-error',
  CERTIFICADO_EMITIDO: 'bg-ok ring-2 ring-ok/30 ring-offset-1',
  CERTIFICADO_REVOCADO: 'bg-error ring-2 ring-error/30 ring-offset-1',
}

export function Insignia({ estado, texto }: { estado: EstadoExpediente; texto: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-riel bg-anden py-1 pr-2.5 pl-2 text-xs font-semibold text-tinta">
      <span aria-hidden className={`size-2 rounded-full ${PUNTO[estado]}`} />
      {texto}
    </span>
  )
}

/** Historial del expediente dibujado como una línea de metro: cada evento es una estación. */
export function LineaDeTiempo({ eventos }: { eventos: Evento[] }) {
  return (
    <ol className="grid">
      {eventos.map((ev, i) => {
        const ultima = i === eventos.length - 1
        return (
          <li key={`${ev.momento}-${i}`} className="relative grid grid-cols-[22px_1fr] gap-3 pb-4 text-sm last:pb-0">
            {!ultima && <span aria-hidden className="absolute top-3.5 -bottom-0.5 left-2 w-1.5 bg-marca" />}
            <span aria-hidden
              className={`relative z-10 size-[22px] rounded-full border-[5px] border-marca bg-placa ${ultima ? 'ring-4 ring-marca-suave' : ''}`} />
            <div className="min-w-0">
              <p className="font-semibold">{TEXTO_ACCION[ev.accion] ?? ev.accion}</p>
              <p className="text-xs text-tinta-2">
                {new Date(ev.momento).toLocaleString('es-MX')} · {ev.actor}
              </p>
              {ev.motivo && <p className="mt-1 text-tinta">“{ev.motivo}”</p>}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
