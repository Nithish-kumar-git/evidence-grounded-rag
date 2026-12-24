import { cpSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const path = relative => fileURLToPath(new URL(relative, import.meta.url))
const output = path('./dist-public')

// The same PDFs that the server indexes, so a citation can open its source page.
const samples = {
  name: 'copy-sample-documents',
  apply: 'build',
  closeBundle() { cpSync(path('../rag_demo/hosted/samples'), `${output}/samples`, { recursive: true }) },
}

export default defineConfig({
  root: path('./public-demo'),
  envDir: false, // Credentials never belong in frontend configuration.
  publicDir: false,
  plugins: [react(), samples],
  css: { postcss: { plugins: [] } },
  server: {
    host: '127.0.0.1', port: 5175, strictPort: true,
    proxy: { '/rag': 'http://127.0.0.1:8002' },
  },
  build: { outDir: output, emptyOutDir: true, assetsInlineLimit: 0 },
})
