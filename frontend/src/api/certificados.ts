import { pedir } from './cliente'

export type Certificado = {
  id: string
  serie: string
  sujeto: string
  huella_sha256: string
  vigente_desde: string
  vigente_hasta: string
  estado: 'VIGENTE' | 'REVOCADO'
  vencido: boolean
  dias_restantes: number
  /** Vigente y en sus últimos días: se renueva con la llave actual, sin cita */
  puede_renovar: boolean
  motivo_revocacion: string | null
  fecha_revocacion: string | null
}

/** Motivos que puede elegir el titular (el backend los repite en expedientes/servicio.py: MOTIVOS_TITULAR). */
export const MOTIVOS_TITULAR: Record<string, string> = {
  perdida_medio: 'Perdí la memoria USB o el equipo con mi llave',
  robo: 'Me robaron la memoria USB o el equipo con mi llave',
  compromiso_llave: 'Otra persona conoce mi contraseña o pudo usar mi llave',
  solicitud_titular: 'Ya no necesito mi certificado',
}

export const certificados = {
  /** `contrasena` es la de la CUENTA (reautenticación). La de la llave nunca sale del navegador. */
  solicitar: (csr: string, contrasena: string) =>
    pedir<Certificado>('POST', '/api/expedientes/mio/certificado/', { csr, contrasena }),
  mios: () => pedir<Certificado[]>('GET', '/api/certificados/mios/'),
  revocar: (id: string, motivo_revocacion: string, detalle: string, contrasena: string) =>
    pedir<Certificado>('POST', `/api/certificados/${id}/revocar/`, { motivo_revocacion, detalle, contrasena }),
  retoRenovacion: () =>
    pedir<{ reto: string; etiqueta: string; serie: string }>('POST', '/api/certificados/renovacion/reto/'),
  renovar: (firma_reto: string, csr: string) =>
    pedir<Certificado>('POST', '/api/certificados/renovacion/', { firma_reto, csr }),
  urlCer: (id: string) => `/api/certificados/${id}/descargar/`,
  urlCadena: '/pki/emisora.cer',
  urlRaiz: '/pki/raiz.cer',
}
