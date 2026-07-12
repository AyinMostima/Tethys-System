import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src')
    }
  },
  // Auto-select available port: if default port is occupied or blocked
  // (e.g. by Windows Hyper-V TCP exclusion ranges), Vite will try the next one.
  // Port can be overridden via VITE_PORT env var from launcher.py.
  server: {
    port: parseInt(process.env.VITE_PORT || '1420', 10),
    strictPort: false,
    host: true
  },
  build: {
    // Tauri uses Chromium
    target: ['es2021', 'chrome100', 'safari13'],
    minify: !process.env.TAURI_DEBUG ? 'esbuild' : false,
    sourcemap: !!process.env.TAURI_DEBUG
  },
  // Environment variables starting with TAURI_ are exposed to the client
  envPrefix: ['VITE_', 'TAURI_']
})
