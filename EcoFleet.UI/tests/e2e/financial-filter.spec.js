import { expect, test } from '@playwright/test'

// Veriler scripts/seed_e2e.py ile hazırlanır (CI'da migration'dan sonra çalışır).
const USERNAME = process.env.E2E_USERNAME ?? 'e2e_admin'
const PASSWORD = process.env.E2E_PASSWORD
if (!PASSWORD) throw new Error('E2E_PASSWORD tanımlı değil (koda gömülü değer yoktur)')

test('finansal filtre seçimi alt bileşene yansır (update-filter olayı)', async ({ page }) => {
  await page.goto('/')
  await page.getByPlaceholder('ornek@muski.gov.tr veya 0532...').fill(USERNAME)
  await page.getByPlaceholder('••••••••••••').fill(PASSWORD)
  await page.getByRole('button', { name: /Güvenli Giriş Yap/ }).click()
  await page.getByRole('button', { name: /FİNANSAL ANALİZ/ }).click()

  // Sıra: analiz yılı, ay, tahmin ufku, risk katsayısı
  const yearSelect = page.locator('select.ctrl-select').nth(0)
  const horizonSelect = page.locator('select.ctrl-select').nth(2)

  await yearSelect.selectOption('2025')
  await expect(yearSelect).toHaveValue('2025')

  await horizonSelect.selectOption('24')
  await expect(horizonSelect).toHaveValue('24')
  // Alt bileşen başlığı App'teki filtre durumunu okur; güncelleme gerçekten geri yansımalı
  await expect(page.getByText('GELECEK 24 AY')).toBeVisible()
})
