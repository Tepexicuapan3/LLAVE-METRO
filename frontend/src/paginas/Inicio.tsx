import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ErrorApi } from '../api/cliente'
import { cuentas } from '../api/cuentas'
import { consultarSalud, type Salud } from '../api/salud'
import { MiTramite } from '../componentes/MiTramite'
import { Aviso, Boton, Campo, Marco, Tarjeta } from '../componentes/ui'
import { useSesion } from '../sesion'

export function Inicio() {
  const { perfil } = useSesion()
  if (!perfil) return null
  const admin = perfil.roles.includes('ADMIN') && perfil.mfa
  const revisa = perfil.mfa && perfil.roles.some((r) => ['VERIFICADOR', 'APROBADOR', 'AUDITOR'].includes(r))

  return (
    <Marco ancho="max-w-3xl">
      <h1 className="mb-6 text-2xl font-semibold">Hola, {perfil.nombre || perfil.numero_empleado}</h1>
      <div className="grid gap-6 md:grid-cols-2">
        <Tarjeta titulo="Mi cuenta">
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-slate-500">Número</dt>
            <dd>{perfil.numero_empleado}</dd>
            <dt className="text-slate-500">Nombre</dt>
            <dd>{perfil.nombre_completo || '—'}</dd>
            <dt className="text-slate-500">CURP</dt>
            <dd className="font-mono">{perfil.curp ?? '—'}</dd>
            <dt className="text-slate-500">Correo</dt>
            <dd>{perfil.correo || '—'}</dd>
            <dt className="text-slate-500">Roles</dt>
            <dd>{perfil.roles.join(', ') || '—'}</dd>
          </dl>
          {admin && (
            <Link to="/personal" className="mt-4 block text-sm underline">
              Administrar personal y roles →
            </Link>
          )}
          {revisa && (
            <Link to="/expedientes" className="mt-2 block text-sm underline">
              Bandeja de expedientes →
            </Link>
          )}
          {perfil.mfa && perfil.roles.includes('AUDITOR') && (
            <Link to="/bitacora" className="mt-2 block text-sm underline">
              Bitácora →
            </Link>
          )}
        </Tarjeta>
        <MiTramite />
        <CambiarContrasena />
        <EstadoSistema />
      </div>
    </Marco>
  )
}

function CambiarContrasena() {
  const [actual, setActual] = useState('')
  const [nueva, setNueva] = useState('')
  const [repetida, setRepetida] = useState('')
  const [aviso, setAviso] = useState<{ tipo: 'ok' | 'error'; texto: string } | null>(null)
  const [ocupado, setOcupado] = useState(false)

  async function enviar(ev: FormEvent) {
    ev.preventDefault()
    if (nueva !== repetida) {
      setAviso({ tipo: 'error', texto: 'Las contraseñas nuevas no coinciden' })
      return
    }
    setOcupado(true)
    setAviso(null)
    try {
      await cuentas.cambiarContrasena(actual, nueva)
      setActual('')
      setNueva('')
      setRepetida('')
      setAviso({ tipo: 'ok', texto: 'Contraseña cambiada' })
    } catch (e) {
      setAviso({ tipo: 'error', texto: e instanceof ErrorApi ? e.message : 'Ocurrió un error inesperado' })
    } finally {
      setOcupado(false)
    }
  }

  return (
    <Tarjeta titulo="Cambiar contraseña">
      {aviso && <Aviso tipo={aviso.tipo}>{aviso.texto}</Aviso>}
      <form onSubmit={enviar}>
        <Campo etiqueta="Actual" name="actual" type="password" required value={actual}
          onChange={(e) => setActual(e.target.value)} autoComplete="current-password" />
        <Campo etiqueta="Nueva" name="nueva" type="password" required value={nueva}
          onChange={(e) => setNueva(e.target.value)} autoComplete="new-password" />
        <Campo etiqueta="Repite la nueva" name="repetida_nueva" type="password" required value={repetida}
          onChange={(e) => setRepetida(e.target.value)} autoComplete="new-password" />
        <Boton disabled={ocupado}>Cambiar</Boton>
      </form>
    </Tarjeta>
  )
}

function EstadoSistema() {
  const [salud, setSalud] = useState<Salud | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    consultarSalud()
      .then(setSalud)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'No se pudo consultar'))
  }, [])

  return (
    <Tarjeta titulo="Estado del sistema">
      {error && <p className="text-sm text-red-700">{error}</p>}
      {!error && !salud && <p className="text-sm text-slate-500">Consultando…</p>}
      {salud && (
        <dl className="grid grid-cols-2 gap-1 text-sm">
          <dt className="text-slate-500">Backend</dt>
          <dd className={salud.estado === 'ok' ? 'text-green-700' : 'text-red-700'}>
            {salud.estado === 'ok' ? 'OK' : 'Degradado'}
          </dd>
          <dt className="text-slate-500">Base de datos</dt>
          <dd className={salud.base === 'ok' ? 'text-green-700' : 'text-red-700'}>{salud.base}</dd>
          <dt className="text-slate-500">Entorno</dt>
          <dd>{salud.entorno}</dd>
          <dt className="text-slate-500">Versión</dt>
          <dd>{salud.version}</dd>
        </dl>
      )}
    </Tarjeta>
  )
}
