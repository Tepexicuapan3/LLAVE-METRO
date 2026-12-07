import { certificados, type Certificado } from '../api/certificados'
import { guardar, leeme } from '../lib/descargas'
import { Aviso } from './ui'

/** Los cuatro archivos del titular, al emitir o al renovar. El .key solo existe mientras esta página siga abierta. */
export function ArchivosFirma({ numero, llave, cert, titulo }: {
  numero: string
  llave: Uint8Array
  cert: Certificado
  titulo: string
}) {
  const vence = new Date(cert.vigente_hasta).toLocaleDateString('es-MX')
  return (
    <div>
      <Aviso tipo="ok">{titulo} Guarda los cuatro archivos en tu memoria USB.</Aviso>
      <dl className="mb-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt className="text-slate-500">Serie</dt><dd className="break-all font-mono text-xs">{cert.serie}</dd>
        <dt className="text-slate-500">Vigente hasta</dt><dd>{vence}</dd>
        <dt className="text-slate-500">Huella</dt><dd className="break-all font-mono text-xs">{cert.huella_sha256}</dd>
      </dl>
      <div className="grid gap-2 sm:grid-cols-2">
        <button onClick={() => guardar(`${numero}.key`, llave, 'application/pkcs8')}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm">1 · {numero}.key (llave privada)</button>
        <a href={certificados.urlCer(cert.id)} download
          className="rounded-md border border-slate-300 px-3 py-2 text-center text-sm">2 · {numero}.cer (certificado)</a>
        <a href={certificados.urlCadena} download="ac-emisora.cer"
          className="rounded-md border border-slate-300 px-3 py-2 text-center text-sm">3 · ac-emisora.cer (cadena)</a>
        <button onClick={() => guardar('LEEME.txt', leeme(numero, cert.serie, vence), 'text/plain;charset=utf-8')}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm">4 · LEEME.txt (instrucciones)</button>
      </div>
      <p className="mt-4 text-xs text-slate-500">
        El .key solo se puede volver a descargar mientras esta página siga abierta. Después, LLAVE METRO ya no lo tiene:
        nunca lo tuvo.
      </p>
    </div>
  )
}
