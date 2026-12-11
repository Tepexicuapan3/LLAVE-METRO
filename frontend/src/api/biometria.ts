import { pedir } from './cliente'
import type { Expediente } from './expedientes'

export type Modalidad = 'FINGERPRINT' | 'IRIS' | 'FACE'

/** Lo que entrega el lector. En PRUEBAS: { tipo: 'simulada', token } (el "dedo" es un texto). */
export type Muestra = { tipo: 'simulada'; token: string }

export type Catalogo = {
  modalidades: Record<Modalidad, string>
  posiciones: Record<Modalidad, string[]>
  autorizan: Modalidad[]
  driver: string
}

export type Enrolamiento = {
  id: string
  modalidad: Modalidad
  posicion: string
  proveedor: string
  calidad: number | null
  verificador: string
  creado: string
}

/** Lo que ve el verificador: si el titular ya consintió y qué tiene enrolado */
export type EstadoBiometria = { consentimiento: boolean; enrolados: Enrolamiento[] }

export type EnVentanilla = Expediente & { enrolados: Enrolamiento[]; puede_emitir: boolean; motivo: string }

export type Comprobacion = {
  id: string
  resultado: 'COINCIDE' | 'NO_COINCIDE'
  puntaje: number
  modalidad: Modalidad
  vence: string
}

export type Emitido = {
  id: string
  serie: string
  huella_sha256: string
  vigente_hasta: string
  numero_empleado: string
  nombre_completo: string
  /** El .cer en DER, para guardarlo en la USB desde la ventanilla */
  cer_b64: string
}

export const biometria = {
  catalogo: () => pedir<Catalogo>('GET', '/api/biometria/catalogo/'),
  enrolados: (exp: string) => pedir<EstadoBiometria>('GET', `/api/expedientes/${exp}/biometria/`),
  enrolar: (exp: string, modalidad: Modalidad, posicion: string, muestra: Muestra) =>
    pedir<EstadoBiometria>('POST', `/api/expedientes/${exp}/biometria/`, { modalidad, posicion, muestra }),
  /** El TITULAR, desde su sesión: consentimiento expreso para datos sensibles */
  consentir: () => pedir<{ consentimiento_biometrico: boolean }>('POST', '/api/expedientes/mio/consentimiento-biometrico/',
    { acepto: true }),
  ventanilla: (q: string) => pedir<EnVentanilla[]>('GET', `/api/ventanilla/?q=${encodeURIComponent(q)}`),
  comparar: (exp: string, modalidad: Modalidad, posicion: string, muestra: Muestra) =>
    pedir<Comprobacion>('POST', `/api/ventanilla/${exp}/comparar/`, { modalidad, posicion, muestra }),
  emitir: (exp: string, csr: string, comprobacion: string) =>
    pedir<Emitido>('POST', `/api/ventanilla/${exp}/certificado/`, { csr, comprobacion }),
}

export const NOMBRE_POSICION: Record<string, string> = {
  PULGAR_DERECHO: 'Pulgar derecho', INDICE_DERECHO: 'Índice derecho', MEDIO_DERECHO: 'Medio derecho',
  PULGAR_IZQUIERDO: 'Pulgar izquierdo', INDICE_IZQUIERDO: 'Índice izquierdo', MEDIO_IZQUIERDO: 'Medio izquierdo',
  OJO_DERECHO: 'Ojo derecho', OJO_IZQUIERDO: 'Ojo izquierdo', FRONTAL: 'Frontal',
}
