import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import type { Rol } from './api/cuentas'
import { AvisoPrivacidad } from './paginas/AvisoPrivacidad'
import { Bitacora } from './paginas/Bitacora'
import { Entrar } from './paginas/Entrar'
import { Expedientes } from './paginas/Expedientes'
import { Inicio } from './paginas/Inicio'
import { Personal } from './paginas/Personal'
import { Registro } from './paginas/Registro'
import { Ventanilla } from './paginas/Ventanilla'
import { ProveedorSesion, useSesion } from './sesion'

export function App() {
  return (
    <ProveedorSesion>
      <BrowserRouter>
        <Routes>
          <Route path="/entrar" element={<SoloSinSesion><Entrar /></SoloSinSesion>} />
          <Route path="/registro" element={<SoloSinSesion><Registro /></SoloSinSesion>} />
          <Route path="/" element={<ConSesion><Inicio /></ConSesion>} />
          <Route path="/personal" element={<ConSesion roles={['ADMIN']}><Personal /></ConSesion>} />
          <Route path="/expedientes"
            element={<ConSesion roles={['VERIFICADOR', 'APROBADOR', 'AUDITOR']}><Expedientes /></ConSesion>} />
          <Route path="/ventanilla" element={<ConSesion roles={['OFICIAL_EMISION']}><Ventanilla /></ConSesion>} />
          <Route path="/bitacora" element={<ConSesion roles={['AUDITOR']}><Bitacora /></ConSesion>} />
          {/* Público: se lee antes de registrarse */}
          <Route path="/aviso-privacidad" element={<AvisoPrivacidad />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </ProveedorSesion>
  )
}

function Cargando() {
  return <p className="p-8 text-center text-tinta-2">Cargando…</p>
}

function ConSesion({ children, roles }: { children: ReactNode; roles?: Rol[] }) {
  const { perfil } = useSesion()
  if (perfil === undefined) return <Cargando />
  if (perfil === null) return <Navigate to="/entrar" replace />
  // Solo esconde la pantalla: quien decide es el servidor (rol de personal + sesión con TOTP)
  if (roles && !(perfil.mfa && perfil.roles.some((r) => roles.includes(r)))) return <Navigate to="/" replace />
  return <>{children}</>
}

function SoloSinSesion({ children }: { children: ReactNode }) {
  const { perfil } = useSesion()
  if (perfil === undefined) return <Cargando />
  if (perfil) return <Navigate to="/" replace />
  return <>{children}</>
}
