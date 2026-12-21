import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // In development the API runs on :8000; in production the backend
      // serves this app's built files, so /api is same-origin either way.
      '/api': 'http://localhost:8000',
    },
  },
})
