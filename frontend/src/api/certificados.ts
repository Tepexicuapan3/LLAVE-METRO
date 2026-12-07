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
  motivo_revocacion: string | null
  fecha_revocacion: string | null
}

export const certificados = {
  /** `contrasena` es la de la CUENTA (reautenticación). La de la llave nunca sale del navegador. */
  solicitar: (csr: string, contrasena: string) =>
    pedir<Certificado>('POST', '/api/expedientes/mio/certificado/', { csr, contrasena }),
  mios: () => pedir<Certificado[]>('GET', '/api/certificados/mios/'),
  urlCer: (id: string) => `/api/certificados/${id}/descargar/`,
  urlCadena: '/pki/emisora.cer',
  urlRaiz: '/pki/raiz.cer',
}
