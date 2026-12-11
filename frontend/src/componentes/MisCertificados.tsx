import { useCallback, useEffect, useState } from 'react'
import { ErrorApi } from '../api/cliente'
import { certificados, type Certificado } from '../api/certificados'
import { RenovarCertificado } from './RenovarCertificado'
import { RevocarCertificado } from './RevocarCertificado'
import { Aviso } from './ui'

/** Los certificados del titular: descargar, revocar y renovar. El .key lo tiene él (LLAVE METRO nunca lo tuvo). */
export function MisCertificados({ numero, alCambiar }: { numero: string; alCambiar: () => void }) {
  const [lista, setLista] = useState<Certificado[] | null>(null)
  const [error, setError] = useState('')
  const [abierto, setAbierto] = useState<{ id: string; que: 'revocar' | 'renovar' } | null>(null)

  const cargar = useCallback(() => {
    certificados.mios().then(setLista)
      .catch((e: unknown) => setError(e instanceof ErrorApi ? e.message : 'No se pudieron consultar'))
  }, [])
  useEffect(cargar, [cargar])

  const terminar = () => {
    setAbierto(null)
    cargar()
    alCambiar()
  }

  if (error) return <Aviso>{error}</Aviso>
  if (!lista) return null
  return (
    <div className="mb-4 space-y-3">
      {lista.map((c) => {
        const vigente = c.estado === 'VIGENTE' && !c.vencido
        const estado = c.estado === 'REVOCADO' ? 'Revocado' : c.vencido ? 'Vencido' : 'Vigente'
        const color = vigente ? 'text-ok' : 'text-error'
        return (
          <div key={c.id} className="rounded-control border border-riel p-3 text-sm">
            <div className="flex items-center justify-between">
              <span className={`font-medium ${color}`}>{estado}</span>
              <span className="text-xs text-tinta-2">
                hasta {new Date(c.vigente_hasta).toLocaleDateString('es-MX')}
                {vigente && ` · quedan ${c.dias_restantes} días`}
              </span>
            </div>
            <p className="mt-1 break-all font-mono text-xs text-tinta-2">Serie {c.serie}</p>
            {c.motivo_revocacion && <p className="mt-1 text-xs text-error">Motivo: {c.motivo_revocacion}</p>}
            <div className="mt-2 flex flex-wrap gap-3 text-xs">
              <a href={certificados.urlCer(c.id)} download className="underline">Descargar .cer</a>
              <a href={certificados.urlCadena} download="ac-emisora.cer" className="underline">Cadena (ac-emisora.cer)</a>
              {vigente && c.puede_renovar && (
                <button className="underline" onClick={() => setAbierto({ id: c.id, que: 'renovar' })}>Renovar</button>
              )}
              {vigente && (
                <button className="text-error underline" onClick={() => setAbierto({ id: c.id, que: 'revocar' })}>
                  Reportar pérdida o revocar
                </button>
              )}
            </div>
            {vigente && !c.puede_renovar && (
              <p className="mt-1 text-xs text-tinta-2">Podrás renovarlo, sin cita, en sus últimos días de vigencia.</p>
            )}
            {abierto?.id === c.id && abierto.que === 'revocar' && (
              <RevocarCertificado cert={c} alTerminar={terminar} alCancelar={() => setAbierto(null)} />
            )}
            {abierto?.id === c.id && abierto.que === 'renovar' && (
              <RenovarCertificado numero={numero} alTerminar={terminar} alCancelar={() => setAbierto(null)} />
            )}
          </div>
        )
      })}
    </div>
  )
}
