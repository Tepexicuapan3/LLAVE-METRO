import { pedir } from './cliente'

export type EstadoExpediente =
  | 'REGISTRADO'
  | 'EN_REVISION'
  | 'PENDIENTE_DE_CORRECCION'
  | 'IDENTIDAD_VALIDADA'
  | 'APROBADO'
  | 'RECHAZADO'
  | 'CERTIFICADO_EMITIDO'
  | 'CERTIFICADO_REVOCADO'

export type Accion = 'enviar' | 'validar_identidad' | 'pedir_correccion' | 'rechazar' | 'aprobar' | 'revocar'

export type DatosTitular = {
  numero_empleado: string
  nombre: string
  apellido_paterno: string
  apellido_materno: string
  nombre_completo: string
  curp: string | null
  correo: string
  telefono: string
}

export type Evento = {
  accion: string
  de: string
  a: string
  motivo: string
  momento: string
  actor: string
  datos: Record<string, unknown>
}

export type Expediente = {
  id: string
  estado: EstadoExpediente
  estado_texto: string
  motivo: string
  creado: string
  actualizado: string
  titular: DatosTitular
  verificador: string | null
  aprobador: string | null
  acciones: Accion[]
  eventos?: Evento[]
}

export type MiExpediente = {
  expediente: Expediente | null
  abierto: boolean
  datos_editables: boolean
  /** La firma se genera en la ventanilla, no desde casa */
  emision_presencial: boolean
  /** Ya aceptó el tratamiento de sus datos biométricos */
  consentimiento_biometrico: boolean
}

export type CambiosDatos = Partial<{
  nombre: string
  apellido_paterno: string
  apellido_materno: string
  curp: string
  correo: string
  telefono: string
}>

export type Validacion = {
  identificacion: string
  vigente: boolean
  coincide_foto: boolean
  coincide_datos: boolean
  /** Evidencia mínima del documento (nunca la imagen ni el folio completo) */
  ultimos_digitos: string
  vigencia: string
  /** SHA-256 del escaneo, calculado en el navegador: el escaneo NO se sube */
  huella_escaneo: string
}

export const IDENTIFICACIONES = ['INE', 'PASAPORTE', 'CEDULA_PROFESIONAL', 'CARTILLA_MILITAR']

export const expedientes = {
  mio: () => pedir<MiExpediente>('GET', '/api/expedientes/mio/'),
  abrir: () => pedir<MiExpediente>('POST', '/api/expedientes/mio/'),
  enviar: () => pedir<{ expediente: Expediente }>('POST', '/api/expedientes/mio/enviar/'),
  actualizarDatos: (c: CambiosDatos) => pedir<DatosTitular>('PUT', '/api/expedientes/mio/datos/', c),
  lista: (estado: string, q: string) =>
    pedir<{ estados: Record<string, string>; expedientes: Expediente[] }>(
      'GET',
      `/api/expedientes/?estado=${encodeURIComponent(estado)}&q=${encodeURIComponent(q)}`,
    ),
  detalle: (id: string) => pedir<Expediente>('GET', `/api/expedientes/${id}/`),
  transicion: (id: string, accion: Accion, motivo = '', datos: Record<string, unknown> = {}) =>
    pedir<Expediente>('POST', `/api/expedientes/${id}/transicion/`, { accion, motivo, datos }),
}

/** Qué significa cada estado para el titular, en sus palabras. */
export const EXPLICACION: Record<EstadoExpediente, string> = {
  REGISTRADO: 'Revisa que tus datos estén tal como aparecen en tu identificación y envía tu trámite a revisión.',
  EN_REVISION: 'Acude con un verificador con tu identificación oficial vigente: confirmará tu identidad y registrará tu huella o iris.',
  PENDIENTE_DE_CORRECCION: 'Hay algo que corregir. Lee el motivo, ajusta tus datos y vuelve a enviar.',
  IDENTIDAD_VALIDADA: 'Tu identidad fue confirmada. Falta la aprobación de la emisión.',
  APROBADO: 'Tu trámite fue aprobado. Acude a la ventanilla con tu identificación y una memoria USB: ahí se comprueba tu huella y generas tu firma con tu propia contraseña.',
  RECHAZADO: 'Tu trámite fue rechazado. Lee el motivo; puedes iniciar uno nuevo.',
  CERTIFICADO_EMITIDO: 'Tu certificado está emitido.',
  CERTIFICADO_REVOCADO: 'Tu certificado fue revocado. Puedes iniciar un trámite nuevo.',
}

export const TEXTO_ACCION: Record<string, string> = {
  abrir: 'Trámite iniciado',
  enviar: 'Enviado a revisión',
  validar_identidad: 'Identidad validada',
  pedir_correccion: 'Corrección solicitada',
  rechazar: 'Rechazado',
  aprobar: 'Emisión aprobada',
  emitir: 'Certificado emitido',
  revocar: 'Certificado revocado',
}
