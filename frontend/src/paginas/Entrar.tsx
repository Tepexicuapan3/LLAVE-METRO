import { useState, type FormEvent } from 'react'
import QRCode from 'qrcode'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorApi } from '../api/cliente'
import { cuentas, type RespuestaLogin } from '../api/cuentas'
import { Aviso, Boton, Campo, Marco, Tarjeta } from '../componentes/ui'
import { useSesion } from '../sesion'

type Paso =
  | { tipo: 'contrasena' }
  | { tipo: 'cambio' }
  | { tipo: 'alta'; secreto: string; uri: string; qr: string }
  | { tipo: 'codigo' }

export function Entrar() {
  const { entrar } = useSesion()
  const ir = useNavigate()
  const [paso, setPaso] = useState<Paso>({ tipo: 'contrasena' })
  const [numero, setNumero] = useState('')
  const [contrasena, setContrasena] = useState('')
  const [codigo, setCodigo] = useState('')
  const [nueva, setNueva] = useState('')
  const [repetida, setRepetida] = useState('')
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

  /** Lo que sigue después de la contraseña (o de cambiar la temporal). */
  async function seguir(r: RespuestaLogin) {
    if ('perfil' in r) {
      entrar(r.perfil)
      ir('/')
    } else if ('requiere_cambio_contrasena' in r) {
      setPaso({ tipo: 'cambio' })
    } else if (r.requiere_alta_totp) {
      const alta = await cuentas.altaTotp()
      // El QR se dibuja aquí, en el navegador: el secreto no sale a ningún servicio externo
      setPaso({ tipo: 'alta', ...alta, qr: await QRCode.toDataURL(alta.uri, { margin: 1, width: 360 }) })
    } else {
      setPaso({ tipo: 'codigo' })
    }
  }

  function enviarContrasena(ev: FormEvent) {
    ev.preventDefault()
    void intentar(async () => {
      const r = await cuentas.login(numero.trim(), contrasena)
      setContrasena('')
      await seguir(r)
    })
  }

  function enviarCambio(ev: FormEvent) {
    ev.preventDefault()
    if (nueva !== repetida) {
      setError('Las contraseñas no coinciden')
      return
    }
    void intentar(async () => {
      const r = await cuentas.cambiarTemporal(nueva)
      setNueva('')
      setRepetida('')
      await seguir(r)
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

        {paso.tipo === 'cambio' && (
          <form onSubmit={enviarCambio}>
            <Aviso tipo="info">
              Entraste con una contraseña temporal. Elige la tuya: el administrador no la conocerá.
            </Aviso>
            <Campo etiqueta="Contraseña nueva" name="nueva" type="password" required value={nueva}
              onChange={(e) => setNueva(e.target.value)} autoComplete="new-password" ayuda="Mínimo 10 caracteres" />
            <Campo etiqueta="Repítela" name="repetida" type="password" required value={repetida}
              onChange={(e) => setRepetida(e.target.value)} autoComplete="new-password" />
            <Boton disabled={ocupado || !nueva}>Guardar y continuar</Boton>
          </form>
        )}

        {paso.tipo === 'alta' && (
          <form onSubmit={enviarCodigo}>
            <Aviso tipo="info">
              Como personal de LLAVE METRO necesitas un segundo factor. Escanea el código con tu app autenticadora
              (Microsoft Authenticator, Google Authenticator, FreeOTP) y escribe el código de 6 dígitos que te muestre.
            </Aviso>
            <img src={paso.qr} alt="Código QR para la app autenticadora" className="mx-auto mb-3 w-48 rounded border" />
            <p className="mb-1 text-xs font-medium uppercase text-slate-500">¿No puedes escanear? Escribe esta clave</p>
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
