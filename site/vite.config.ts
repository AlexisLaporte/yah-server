import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Construit dans yah/static/app, que yah sert sous /app (yah/routes/site.py). La politique de contenu n'admet ni script
// en ligne ni source extérieure : rien n'est mis dans la page. Un fichier par page, au nom tiré de son contenu.
export default defineConfig({
  base: '/app/',
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  build: { outDir: '../yah/static/app', emptyOutDir: true, assetsInlineLimit: 0, modulePreload: { polyfill: false } },
  server: { proxy: { '/api': 'http://127.0.0.1:5010' } },
  test: { environment: 'jsdom' },
})
