import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // During development React runs on port 5173 and Django on port 8000.
    // Vite passes every /api request on to Django, so the browser sees one site.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
