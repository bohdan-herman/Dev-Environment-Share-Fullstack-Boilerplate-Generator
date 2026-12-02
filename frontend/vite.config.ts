import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Adresa backendu pro vývojový server – požadavky na /api se přesměrují na něj,
// takže frontend i backend běží pro prohlížeč na stejné adrese (bez CORS).
const backendUrl = process.env.VITE_BACKEND_URL ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // 3D scéna se načítá líně – bez tohoto by Vite knihovny objevil až za běhu
  // a stránku by při prvním otevření scény znovu načetl.
  optimizeDeps: {
    include: ['three', '@react-three/fiber', 'motion/react'],
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: backendUrl,
        changeOrigin: true,
      },
    },
  },
})
