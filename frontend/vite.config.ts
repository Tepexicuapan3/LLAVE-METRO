import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

/**
 * Servidor de DESARROLLO del portal. El navegador pide todo aquí (mismo origen: sin CORS y con la cookie de sesión):
 *   /api/*  → backend de LLAVE METRO (VITE_BACKEND, por defecto http://127.0.0.1:8500)
 *   /pki/*  → raíz, CRL y OCSP de la AC de laboratorio (fase 4)
 * Ojo: WebCrypto (generar la llave) exige https o localhost. Desde otra PC por http://IP no funciona.
 */
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const backend = env.VITE_BACKEND || 'http://127.0.0.1:8500'
  return {
    plugins: [react(), tailwindcss()],
    server: {
      host: env.VITE_HOST || 'localhost',
      port: 5175,
      strictPort: true,
      proxy: {
        '/api': { target: backend, changeOrigin: true },
        '/pki': { target: backend, changeOrigin: true },
      },
    },
  }
})
