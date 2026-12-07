export type Salud = {
  estado: 'ok' | 'degradado'
  base: 'ok' | 'error'
  entorno: string
  version: string
}

export async function consultarSalud(): Promise<Salud> {
  const r = await fetch('/api/salud/')
  // 503 también trae el cuerpo con el detalle: se muestra igual
  if (r.status !== 200 && r.status !== 503) throw new Error(`El backend respondió ${r.status}`)
  return (await r.json()) as Salud
}
