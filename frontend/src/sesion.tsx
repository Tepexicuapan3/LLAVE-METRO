import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { cuentas, type Perfil } from './api/cuentas'

type Sesion = {
  /** undefined = todavía consultando; null = sin sesión */
  perfil: Perfil | null | undefined
  entrar: (p: Perfil) => void
  salir: () => Promise<void>
}

const Contexto = createContext<Sesion | null>(null)

export function ProveedorSesion({ children }: { children: ReactNode }) {
  const [perfil, setPerfil] = useState<Perfil | null | undefined>(undefined)

  useEffect(() => {
    // Sin sesión (403) o sin backend: en ambos casos se muestra la pantalla de entrada
    cuentas
      .yo()
      .then(setPerfil)
      .catch(() => setPerfil(null))
  }, [])

  const salir = useCallback(async () => {
    try {
      await cuentas.salir()
    } finally {
      setPerfil(null)
    }
  }, [])

  return <Contexto.Provider value={{ perfil, entrar: setPerfil, salir }}>{children}</Contexto.Provider>
}

export function useSesion(): Sesion {
  const s = useContext(Contexto)
  if (!s) throw new Error('useSesion fuera de <ProveedorSesion>')
  return s
}
