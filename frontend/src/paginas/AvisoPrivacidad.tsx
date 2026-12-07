import { useEffect, useState, type ReactNode } from 'react'
import { auditoria } from '../api/auditoria'
import { Aviso, Marco, Tarjeta } from '../componentes/ui'

/** Texto plano con negritas **así** (sin HTML: nada del texto se interpreta como código). */
function enLinea(texto: string): ReactNode[] {
  return texto.split(/(\*\*[^*]+\*\*)/g).map((t, i) =>
    t.startsWith('**') && t.endsWith('**') ? <strong key={i}>{t.slice(2, -2)}</strong> : t.replace(/\*/g, ''))
}

/** Markdown mínimo: títulos "## ", listas "- " y párrafos. */
function Documento({ texto }: { texto: string }) {
  return (
    <div className="space-y-3 text-sm leading-relaxed text-slate-800">
      {texto.split(/\n\s*\n/).map((bloque, i) => {
        const lineas = bloque.trim().split('\n')
        if (lineas[0].startsWith('## ')) return <h3 key={i} className="pt-2 text-base font-semibold">{lineas[0].slice(3)}</h3>
        if (lineas.every((l) => l.trim().startsWith('- '))) {
          return <ul key={i} className="list-disc space-y-1 pl-5">{lineas.map((l, j) => <li key={j}>{enLinea(l.trim().slice(2))}</li>)}</ul>
        }
        return <p key={i}>{enLinea(lineas.join(' '))}</p>
      })}
    </div>
  )
}

export function AvisoPrivacidad() {
  const [aviso, setAviso] = useState<{ version: string; texto: string } | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    auditoria.aviso().then(setAviso).catch(() => setError('No se pudo cargar el aviso de privacidad'))
  }, [])
  return (
    <Marco ancho="max-w-3xl">
      <Tarjeta titulo={`Aviso de privacidad${aviso ? ` · versión ${aviso.version}` : ''}`}>
        {error && <Aviso>{error}</Aviso>}
        {aviso && <Documento texto={aviso.texto} />}
      </Tarjeta>
    </Marco>
  )
}
