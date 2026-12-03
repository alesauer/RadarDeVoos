import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
      manifest: {
        id: '/',
        name: 'Radar de Passagens',
        short_name: 'Radar',
        description: 'Monitore preços de passagens aéreas e receba alertas.',
        lang: 'pt-BR',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        display_override: ['standalone', 'minimal-ui'],
        orientation: 'portrait',
        categories: ['travel', 'utilities'],
        background_color: '#F8F7F3',
        theme_color: '#F8F7F3',
        icons: [
          { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
          { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
          { src: 'maskable-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
        shortcuts: [
          { name: 'Novo radar', short_name: 'Novo', url: '/radares/novo', icons: [{ src: 'pwa-192x192.png', sizes: '192x192' }] },
          { name: 'Meus radares', short_name: 'Radares', url: '/', icons: [{ src: 'pwa-192x192.png', sizes: '192x192' }] },
        ],
      },
      workbox: {
        // Nunca servir respostas da API a partir do cache do service worker.
        navigateFallbackDenylist: [/^\/api/],
        cleanupOutdatedCaches: true,
        clientsClaim: true,
        skipWaiting: true,
      },
    }),
  ],
  server: {
    host: true,
    port: 5173,
    // Em desenvolvimento local (npm run dev), encaminha /api para o backend.
    proxy: { '/api': process.env.VITE_DEV_API_PROXY ?? 'http://localhost:5000' },
  },
})
