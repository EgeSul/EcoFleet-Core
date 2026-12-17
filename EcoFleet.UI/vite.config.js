import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    // Yerel geliştirmede /api istekleri API'ye (dev_server.py, 8000) yönlendirilir; CORS gerekmez
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  test: {
    environment: 'jsdom',
    include: ['tests/unit/**/*.spec.js'],
  },
})
