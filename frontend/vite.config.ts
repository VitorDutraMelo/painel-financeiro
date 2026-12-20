import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import { pwa } from './pwa.config'

export default defineConfig({
  plugins: [react(), tailwindcss(), pwa()],
  server: { port: 5173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: { assetsInlineLimit: 0, chunkSizeWarningLimit: 700 },
  test: { environment: 'node', env: { TZ: 'UTC' } },
})
