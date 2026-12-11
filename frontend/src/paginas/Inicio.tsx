import { useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import { cuentas } from '../api/cuentas'
import { consultarSalud, type Salud } from '../api/salud'
import { MiTramite } from '../componentes/MiTramite'
import { Aviso, Boton, Campo, Datos, EncabezadoPagina, Marco, Tarjeta } from '../componentes/ui'
import { useSesion } from '../sesion'

export function Inicio() {
  const { perfil } = useSesion()
  if (!perfil) return null
  return (
    <Marco ancho="max-w-4xl">
      <EncabezadoPagina titulo={`Hola, ${perfil.nombre || perfil.numero_empleado}`}
        detalle="Aquí sigues tu trámite de firma electrónica y administras tu cuenta." />
      <div className="grid gap-6 md:grid-cols-2">
        <Tarjeta titulo="Mi cuenta">
          <Datos filas={[
            ['Número', perfil.numero_empleado, 'mono'],
            ['Nombre', perfil.nombre_completo || '—'],
            ['CURP', perfil.curp ?? '—', 'mono'],
            ['Correo', perfil.correo || '—'],
            ['Roles', perfil.roles.join(', ') || '—'],
          ]} />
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
        <Boton ocupado={ocupado}>Cambiar</Boton>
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
      {error && <p className="text-sm text-error">{error}</p>}
      {!error && !salud && <p className="text-sm text-tinta-2">Consultando…</p>}
      {salud && (
        <dl className="grid grid-cols-2 gap-1 text-sm">
          <dt className="text-tinta-2">Backend</dt>
          <dd className={salud.estado === 'ok' ? 'text-ok' : 'text-error'}>
            {salud.estado === 'ok' ? 'OK' : 'Degradado'}
          </dd>
          <dt className="text-tinta-2">Base de datos</dt>
          <dd className={salud.base === 'ok' ? 'text-ok' : 'text-error'}>{salud.base}</dd>
          <dt className="text-tinta-2">Entorno</dt>
          <dd>{salud.entorno}</dd>
          <dt className="text-tinta-2">Versión</dt>
          <dd>{salud.version}</dd>
        </dl>
      )}
    </Tarjeta>
  )
}
