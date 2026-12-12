import fs from 'node:fs'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// Certs live at the repo root and vite runs from frontend/, so step one level up.
const key = '../.certs/lan-key.pem'
const cert = '../.certs/lan.pem'
const https = fs.existsSync(key) ? { key: fs.readFileSync(key), cert: fs.readFileSync(cert) } : undefined

export default defineConfig({
  plugins: [vue()],
  server: {
    host: true,
    https,
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  build: { outDir: 'dist' },
})