import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// The backend has no CORS setup, so the browser only ever talks to this server.
const api = process.env.TWIGGY_API ?? 'http://localhost:8000'
const proxy = { '/api': api }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
  server: { proxy },
  preview: { proxy },
  test: { environment: 'jsdom', globals: true, setupFiles: './src/test/setup.ts' },
})
