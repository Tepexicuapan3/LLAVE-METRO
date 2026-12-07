import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorApi } from '../api/cliente'
import { cuentas } from '../api/cuentas'
import { Aviso, Boton, Campo, Marco, Tarjeta } from '../componentes/ui'
import { useSesion } from '../sesion'

type Paso = { tipo: 'contrasena' } | { tipo: 'alta'; secreto: string; uri: string } | { tipo: 'codigo' }

export function Entrar() {
  const { entrar } = useSesion()
  const ir = useNavigate()
  const [paso, setPaso] = useState<Paso>({ tipo: 'contrasena' })
  const [numero, setNumero] = useState('')
  const [contrasena, setContrasena] = useState('')
  const [codigo, setCodigo] = useState('')
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)

  async function intentar(accion: () => Promise<void>) {
    setError('')
    setOcupado(true)
    try {
      await accion()
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'Ocurrió un error inesperado')
      // Se venció el tiempo del código: de vuelta a la contraseña
      if (e instanceof ErrorApi && e.estado === 401 && paso.tipo !== 'contrasena' && /venci/i.test(e.message)) {
        setPaso({ tipo: 'contrasena' })
      }
    } finally {
      setOcupado(false)
    }
  }

  function enviarContrasena(ev: FormEvent) {
    ev.preventDefault()
    void intentar(async () => {
      const r = await cuentas.login(numero.trim(), contrasena)
      setContrasena('')
      if ('perfil' in r) {
        entrar(r.perfil)
        ir('/')
      } else if (r.requiere_alta_totp) {
        const alta = await cuentas.altaTotp()
        setPaso({ tipo: 'alta', ...alta })
      } else {
        setPaso({ tipo: 'codigo' })
      }
    })
  }

  function enviarCodigo(ev: FormEvent) {
    ev.preventDefault()
    void intentar(async () => {
      const r = await cuentas.verificarTotp(codigo.trim())
      entrar(r.perfil)
      ir('/')
    })
  }

  return (
    <Marco>
      <Tarjeta titulo="Iniciar sesión">
        {error && <Aviso>{error}</Aviso>}

        {paso.tipo === 'contrasena' && (
          <form onSubmit={enviarContrasena}>
            <Campo etiqueta="Número de empleado" name="numero" autoComplete="username" required value={numero}
              onChange={(e) => setNumero(e.target.value)} />
            <Campo etiqueta="Contraseña" name="contrasena" type="password" autoComplete="current-password" required
              value={contrasena} onChange={(e) => setContrasena(e.target.value)} />
            <Boton disabled={ocupado}>{ocupado ? 'Entrando…' : 'Entrar'}</Boton>
            <p className="mt-4 text-center text-sm text-slate-600">
              ¿Primera vez? <Link to="/registro" className="underline">Regístrate</Link>
            </p>
          </form>
        )}

        {paso.tipo === 'alta' && (
          <form onSubmit={enviarCodigo}>
            <Aviso tipo="info">
              Como personal de LLAVE METRO necesitas un segundo factor. Agrega esta cuenta en tu app autenticadora
              (Microsoft Authenticator, Google Authenticator, FreeOTP) con la clave de abajo y escribe el código de 6
              dígitos que te muestre.
            </Aviso>
            <p className="mb-1 text-xs font-medium uppercase text-slate-500">Clave</p>
            <p className="mb-2 select-all break-all rounded bg-slate-100 p-2 font-mono text-sm">
              {paso.secreto.match(/.{1,4}/g)?.join(' ')}
            </p>
            <a href={paso.uri} className="mb-4 block text-xs text-slate-600 underline">
              Abrir en la app autenticadora de este equipo
            </a>
            <CampoCodigo valor={codigo} cambiar={setCodigo} />
            <Boton disabled={ocupado || codigo.length !== 6}>Confirmar y entrar</Boton>
          </form>
        )}

        {paso.tipo === 'codigo' && (
          <form onSubmit={enviarCodigo}>
            <p className="mb-4 text-sm text-slate-600">Escribe el código de 6 dígitos de tu app autenticadora.</p>
            <CampoCodigo valor={codigo} cambiar={setCodigo} />
            <Boton disabled={ocupado || codigo.length !== 6}>Entrar</Boton>
          </form>
        )}
      </Tarjeta>
    </Marco>
  )
}

function CampoCodigo({ valor, cambiar }: { valor: string; cambiar: (v: string) => void }) {
  return (
    <Campo etiqueta="Código" name="codigo" inputMode="numeric" autoComplete="one-time-code" maxLength={6}
      required autoFocus value={valor} onChange={(e) => cambiar(e.target.value.replace(/\D/g, ''))} />
  )
}
