import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorApi } from '../api/cliente'
import { cuentas, type DatosRegistro } from '../api/cuentas'
import { Aviso, Boton, Campo, Marco, Tarjeta } from '../componentes/ui'
import { useSesion } from '../sesion'

const VACIO: DatosRegistro = {
  numero_empleado: '', curp: '', nombre: '', apellido_paterno: '', apellido_materno: '', correo: '', telefono: '',
  contrasena: '', acepto_aviso: false,
}

export function Registro() {
  const { entrar } = useSesion()
  const ir = useNavigate()
  const [d, setD] = useState<DatosRegistro>(VACIO)
  const [repetida, setRepetida] = useState('')
  const [error, setError] = useState('')
  const [campos, setCampos] = useState<Record<string, string[]>>({})
  const [ocupado, setOcupado] = useState(false)

  const poner = (k: keyof DatosRegistro) => (e: ChangeEvent<HTMLInputElement>) =>
    setD({ ...d, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  async function enviar(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setCampos({})
    if (d.contrasena !== repetida) {
      setCampos({ repetida: ['Las contraseñas no coinciden'] })
      return
    }
    setOcupado(true)
    try {
      const r = await cuentas.registro({ ...d, curp: d.curp.trim().toUpperCase() })
      entrar(r.perfil)
      ir('/')
    } catch (e) {
      if (e instanceof ErrorApi) {
        setError(e.message)
        setCampos(e.campos)
      } else {
        setError('Ocurrió un error inesperado')
      }
    } finally {
      setOcupado(false)
    }
  }

  return (
    <Marco ancho="max-w-xl">
      <Tarjeta titulo="Registro">
        <p className="mb-4 text-sm text-slate-600">
          Captura tus datos tal como aparecen en tu identificación oficial: así se escribirán en tu certificado. Después
          un verificador confirmará tu identidad en persona.
        </p>
        {error && <Aviso>{error}</Aviso>}
        <form onSubmit={enviar} noValidate>
          <div className="grid gap-x-4 sm:grid-cols-2">
            <Campo etiqueta="Número de empleado" name="numero_empleado" required value={d.numero_empleado}
              onChange={poner('numero_empleado')} errores={campos.numero_empleado} autoComplete="username" />
            <Campo etiqueta="CURP" name="curp" required maxLength={18} value={d.curp} onChange={poner('curp')}
              errores={campos.curp} className="uppercase" />
            <Campo etiqueta="Nombre(s)" name="nombre" required value={d.nombre} onChange={poner('nombre')}
              errores={campos.nombre} autoComplete="given-name" />
            <Campo etiqueta="Apellido paterno" name="apellido_paterno" required value={d.apellido_paterno}
              onChange={poner('apellido_paterno')} errores={campos.apellido_paterno} />
            <Campo etiqueta="Apellido materno" name="apellido_materno" value={d.apellido_materno}
              onChange={poner('apellido_materno')} errores={campos.apellido_materno} />
            <Campo etiqueta="Teléfono (opcional)" name="telefono" inputMode="tel" value={d.telefono}
              onChange={poner('telefono')} errores={campos.telefono} autoComplete="tel" />
          </div>
          <Campo etiqueta="Correo" name="correo" type="email" required value={d.correo} onChange={poner('correo')}
            errores={campos.correo} autoComplete="email" />
          <div className="grid gap-x-4 sm:grid-cols-2">
            <Campo etiqueta="Contraseña de tu cuenta" name="contrasena" type="password" required
              value={d.contrasena} onChange={poner('contrasena')} errores={campos.contrasena}
              autoComplete="new-password" ayuda="Mínimo 10 caracteres" />
            <Campo etiqueta="Repítela" name="repetida" type="password" required value={repetida}
              onChange={(e) => setRepetida(e.target.value)} errores={campos.repetida} autoComplete="new-password" />
          </div>
          <p className="mb-4 text-xs text-slate-500">
            Esta es la contraseña para entrar a LLAVE METRO. La de tu llave privada (.key) la eliges después y nunca se
            envía al servidor.
          </p>
          <label className="mb-1 flex items-start gap-2 text-sm">
            <input type="checkbox" checked={d.acepto_aviso} onChange={poner('acepto_aviso')} className="mt-1" />
            <span>
              Leí y acepto el{' '}
              <Link to="/aviso-privacidad" target="_blank" rel="noreferrer" className="underline">aviso de privacidad</Link>.
              Mis datos se usan solo para tramitar mi certificado de firma electrónica.
            </span>
          </label>
          {campos.acepto_aviso?.map((e) => (
            <p key={e} className="mb-2 text-xs text-red-700">{e}</p>
          ))}
          <Boton disabled={ocupado} className="mt-4">{ocupado ? 'Registrando…' : 'Crear mi cuenta'}</Boton>
          <p className="mt-4 text-center text-sm text-slate-600">
            ¿Ya tienes cuenta? <Link to="/entrar" className="underline">Inicia sesión</Link>
          </p>
        </form>
      </Tarjeta>
    </Marco>
  )
}
