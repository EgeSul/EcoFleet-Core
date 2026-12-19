import { defineConfig } from '@playwright/test'

// Backend ayrıca çalışır (CI: uvicorn, seed edilmiş veritabanı). Arayüz derlenmiş dist/ üzerinden sunulur.
export default defineConfig({
  testDir: 'tests/e2e',
  use: {
    baseURL: 'http://127.0.0.1:4173',
    trace: 'on-first-retry',
  },
  webServer: {
    command: 'npm run preview -- --host 127.0.0.1 --port 4173 --strictPort',
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: !process.env.CI,
  },
})
