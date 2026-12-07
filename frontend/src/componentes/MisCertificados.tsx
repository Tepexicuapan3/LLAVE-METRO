import { useEffect, useState } from 'react'
import { ErrorApi } from '../api/cliente'
import { certificados, type Certificado } from '../api/certificados'
import { Aviso } from './ui'

/** Los certificados del titular. Solo lo público: el .key lo tiene él (LLAVE METRO nunca lo tuvo). */
export function MisCertificados() {
  const [lista, setLista] = useState<Certificado[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    certificados.mios().then(setLista)
      .catch((e: unknown) => setError(e instanceof ErrorApi ? e.message : 'No se pudieron consultar'))
  }, [])

  if (error) return <Aviso>{error}</Aviso>
  if (!lista) return null
  return (
    <div className="mb-4 space-y-3">
      {lista.map((c) => {
        const estado = c.estado === 'REVOCADO' ? 'Revocado' : c.vencido ? 'Vencido' : 'Vigente'
        const color = estado === 'Vigente' ? 'text-green-700' : 'text-red-700'
        return (
          <div key={c.id} className="rounded-md border border-slate-200 p-3 text-sm">
            <div className="flex items-center justify-between">
              <span className={`font-medium ${color}`}>{estado}</span>
              <span className="text-xs text-slate-500">
                hasta {new Date(c.vigente_hasta).toLocaleDateString('es-MX')}
              </span>
            </div>
            <p className="mt-1 break-all font-mono text-xs text-slate-600">Serie {c.serie}</p>
            {c.motivo_revocacion && <p className="mt-1 text-xs text-red-700">Motivo: {c.motivo_revocacion}</p>}
            <div className="mt-2 flex flex-wrap gap-3 text-xs">
              <a href={certificados.urlCer(c.id)} download className="underline">Descargar .cer</a>
              <a href={certificados.urlCadena} download="ac-emisora.cer" className="underline">Cadena (ac-emisora.cer)</a>
            </div>
          </div>
        )
      })}
    </div>
  )
}
