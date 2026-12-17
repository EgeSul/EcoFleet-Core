import { expect, test } from '@playwright/test'

// Veriler scripts/seed_e2e.py ile hazırlanır (CI'da migration'dan sonra çalışır).
const USERNAME = process.env.E2E_USERNAME ?? 'e2e_admin'
const PASSWORD = process.env.E2E_PASSWORD
if (!PASSWORD) throw new Error('E2E_PASSWORD tanımlı değil (koda gömülü değer yoktur)')

test('geçerli bilgilerle giriş yapılır ve giriş formu kapanır', async ({ page }) => {
  await page.goto('/')
  await page.getByPlaceholder('ornek@muski.gov.tr veya 0532...').fill(USERNAME)
  await page.getByPlaceholder('••••••••••••').fill(PASSWORD)
  await page.getByRole('button', { name: /Güvenli Giriş Yap/ }).click()
  await expect(page.getByRole('button', { name: /Güvenli Giriş Yap/ })).toHaveCount(0, { timeout: 15000 })
})

test('hatalı parola genel hata mesajı gösterir', async ({ page }) => {
  await page.goto('/')
  await page.getByPlaceholder('ornek@muski.gov.tr veya 0532...').fill(USERNAME)
  await page.getByPlaceholder('••••••••••••').fill('YanlisSifre-2026-deneme')
  await page.getByRole('button', { name: /Güvenli Giriş Yap/ }).click()
  await expect(page.getByText('Kullanıcı adı veya şifre hatalı')).toBeVisible({ timeout: 15000 })
})
