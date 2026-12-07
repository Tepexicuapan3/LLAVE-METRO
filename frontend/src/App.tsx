import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Entrar } from './paginas/Entrar'
import { Inicio } from './paginas/Inicio'
import { Personal } from './paginas/Personal'
import { Registro } from './paginas/Registro'
import { ProveedorSesion, useSesion } from './sesion'

export function App() {
  return (
    <ProveedorSesion>
      <BrowserRouter>
        <Routes>
          <Route path="/entrar" element={<SoloSinSesion><Entrar /></SoloSinSesion>} />
          <Route path="/registro" element={<SoloSinSesion><Registro /></SoloSinSesion>} />
          <Route path="/" element={<ConSesion><Inicio /></ConSesion>} />
          <Route path="/personal" element={<ConSesion admin><Personal /></ConSesion>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </ProveedorSesion>
  )
}

function Cargando() {
  return <p className="p-8 text-center text-slate-500">Cargando…</p>
}

function ConSesion({ children, admin = false }: { children: ReactNode; admin?: boolean }) {
  const { perfil } = useSesion()
  if (perfil === undefined) return <Cargando />
  if (perfil === null) return <Navigate to="/entrar" replace />
  // Solo esconde la pantalla: quien decide es el servidor (rol ADMIN + sesión con TOTP)
  if (admin && !(perfil.roles.includes('ADMIN') && perfil.mfa)) return <Navigate to="/" replace />
  return <>{children}</>
}

function SoloSinSesion({ children }: { children: ReactNode }) {
  const { perfil } = useSesion()
  if (perfil === undefined) return <Cargando />
  if (perfil) return <Navigate to="/" replace />
  return <>{children}</>
}
