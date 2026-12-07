/**
 * Cliente HTTP del portal. Va por el mismo origen (proxy de Vite / Nginx), con la cookie de sesión HttpOnly de Django.
 * Toda petición que cambia algo lleva X-CSRFToken: la cookie `csrftoken` se pide una vez a /api/cuentas/csrf/.
 */

export class ErrorApi extends Error {
  constructor(
    public estado: number,
    mensaje: string,
    /** Errores por campo de un formulario (400 de DRF): { curp: ["…"] } */
    public campos: Record<string, string[]> = {},
  ) {
    super(mensaje)
  }
}

function leerCookie(nombre: string): string | null {
  const par = document.cookie.split('; ').find((c) => c.startsWith(`${nombre}=`))
  return par ? decodeURIComponent(par.slice(nombre.length + 1)) : null
}

async function tokenCsrf(): Promise<string> {
  let token = leerCookie('csrftoken')
  if (!token) {
    await fetch('/api/cuentas/csrf/', { credentials: 'same-origin' })
    token = leerCookie('csrftoken')
  }
  if (!token) throw new ErrorApi(0, 'No se pudo preparar la sesión segura (cookie CSRF)')
  return token
}

function mensajeDe(cuerpo: unknown, estado: number): { mensaje: string; campos: Record<string, string[]> } {
  if (cuerpo && typeof cuerpo === 'object') {
    const obj = cuerpo as Record<string, unknown>
    if (typeof obj.detail === 'string') return { mensaje: obj.detail, campos: {} }
    const campos: Record<string, string[]> = {}
    for (const [k, v] of Object.entries(obj)) {
      if (Array.isArray(v)) campos[k] = v.map(String)
    }
    if (Object.keys(campos).length) return { mensaje: 'Revisa los campos marcados', campos }
  }
  return { mensaje: `El servidor respondió ${estado}`, campos: {} }
}

export async function pedir<T>(metodo: 'GET' | 'POST' | 'PUT' | 'DELETE', ruta: string, cuerpo?: unknown): Promise<T> {
  const cabeceras: Record<string, string> = { Accept: 'application/json' }
  if (metodo !== 'GET') cabeceras['X-CSRFToken'] = await tokenCsrf()
  if (cuerpo !== undefined) cabeceras['Content-Type'] = 'application/json'
  let r: Response
  try {
    r = await fetch(ruta, {
      method: metodo,
      headers: cabeceras,
      credentials: 'same-origin',
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    })
  } catch {
    throw new ErrorApi(0, 'No hay conexión con el servidor')
  }
  if (r.status === 204) return undefined as T
  const datos: unknown = await r.json().catch(() => null)
  if (!r.ok) {
    const { mensaje, campos } = mensajeDe(datos, r.status)
    throw new ErrorApi(r.status, mensaje, campos)
  }
  return datos as T
}
