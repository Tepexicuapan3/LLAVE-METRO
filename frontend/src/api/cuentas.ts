import { pedir } from './cliente'

export type Rol = 'TITULAR' | 'VERIFICADOR' | 'APROBADOR' | 'ADMIN' | 'AUDITOR' | 'OFICIAL_EMISION'

export type Perfil = {
  id: string
  numero_empleado: string
  nombre: string
  apellido_paterno: string
  apellido_materno: string
  nombre_completo: string
  curp: string | null
  correo: string
  telefono: string
  roles: Rol[]
  mfa: boolean
}

export type DatosRegistro = {
  numero_empleado: string
  curp: string
  nombre: string
  apellido_paterno: string
  apellido_materno: string
  correo: string
  telefono: string
  contrasena: string
  acepto_aviso: boolean
}

export type RespuestaLogin =
  | { perfil: Perfil }
  | { requiere_totp: true; requiere_alta_totp: boolean }
  | { requiere_cambio_contrasena: true }

export type AccionCuenta = 'restablecer-contrasena' | 'restablecer-totp' | 'desbloquear' | 'desactivar' | 'activar'

export type Cuenta = {
  id: string
  numero_empleado: string
  nombre_completo: string
  correo: string
  roles: Rol[]
  activo: boolean
  totp: boolean
  bloqueada: boolean
  contrasena_temporal: boolean
}

export const ROLES_PERSONAL: Rol[] = ['VERIFICADOR', 'APROBADOR', 'OFICIAL_EMISION', 'ADMIN', 'AUDITOR']

export const cuentas = {
  yo: () => pedir<Perfil>('GET', '/api/cuentas/yo/'),
  registro: (d: DatosRegistro) => pedir<{ perfil: Perfil }>('POST', '/api/cuentas/registro/', d),
  login: (numero_empleado: string, contrasena: string) =>
    pedir<RespuestaLogin>('POST', '/api/cuentas/login/', { numero_empleado, contrasena }),
  altaTotp: () => pedir<{ secreto: string; uri: string }>('POST', '/api/cuentas/totp/alta/'),
  verificarTotp: (codigo: string) => pedir<{ perfil: Perfil }>('POST', '/api/cuentas/totp/verificar/', { codigo }),
  salir: () => pedir<void>('POST', '/api/cuentas/logout/'),
  cambiarContrasena: (actual: string, nueva: string) =>
    pedir<void>('POST', '/api/cuentas/contrasena/', { actual, nueva }),
  personal: (q: string) =>
    pedir<{ roles_disponibles: Record<string, string>; cuentas: Cuenta[] }>(
      'GET',
      `/api/cuentas/personal/?q=${encodeURIComponent(q)}`,
    ),
  cambiarTemporal: (nueva: string) => pedir<RespuestaLogin>('POST', '/api/cuentas/contrasena/temporal/', { nueva }),
  accionCuenta: (numero: string, accion: AccionCuenta) =>
    pedir<Cuenta & { temporal?: string; vence?: string }>(
      'POST', `/api/cuentas/personal/${encodeURIComponent(numero)}/${accion}/`),
  ponerRoles: (numero: string, roles: Rol[]) =>
    pedir<Cuenta>('PUT', `/api/cuentas/personal/${encodeURIComponent(numero)}/roles/`, { roles }),
}

export function esPersonal(p: Perfil): boolean {
  return p.roles.some((r) => r !== 'TITULAR')
}
