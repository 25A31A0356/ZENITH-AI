import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const backendProxy = process.env.VITE_BACKEND_PROXY || 'http://127.0.0.1:8000'
const basePath = process.env.VITE_BASE_PATH || '/'

export default defineConfig({
  base: basePath,
  plugins: [react()],
  server: {
    port: 5173,
    allowedHosts: true,
    proxy: {
      '/api': {
        target: backendProxy,
        changeOrigin: true,
      },
      '/ws': {
        target: backendProxy.replace(/^http/, 'ws'),
        ws: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
  },
})
