import { test, expect } from '@playwright/test'

const token = process.env.IDM_E2E_TOKEN

// The browser performs the *real* click and POST via the Vite /api proxy.
test('frontend detects the selected storage and executes the diagnostic POST', async ({ page }) => {
  if (!token) throw new Error('IDM_E2E_TOKEN must be set by scripts/test_storage.ps1')
  await page.goto('/')
  await page.getByLabel('API Token').fill(token!)
  const statusPromise = page.waitForResponse(response =>
    response.url().includes('/api/v1/storage/status') && response.request().method() === 'GET',
  )
  await page.getByRole('button', { name: 'Подключиться' }).last().click()
  const statusResponse = await statusPromise
  expect(statusResponse.status()).toBe(200)
  const status = await statusResponse.json()
  const expectedProvider = process.env.IDM_E2E_PROFILE === 'postgres' ? 'postgresql' :
    process.env.IDM_E2E_PROFILE === 's3' ? 's3-compatible' : 'sqlite'
  expect(status.provider).toBe(expectedProvider)
  await expect(page.getByRole('heading', { name: 'Хранилище данных' })).toBeVisible()
  await expect(page.getByText('Готово', { exact: true })).toBeVisible()
  // Provider also appears in the configuration table; scope assertion to the storage metric card.
  const storageCard = page.locator('article.metric-card').filter({
    has: page.getByText('Режим хранения', { exact: true }),
  })
  await expect(storageCard.locator('strong')).toHaveText(status.mode.toUpperCase())
  await expect(storageCard.locator('small')).toHaveText(expectedProvider)

  // API response to actual browser action, not a mocked API result.
  const responsePromise = page.waitForResponse(response =>
    response.url().includes('/api/v1/storage/self-test') && response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: 'Запустить проверку' }).click()
  const response = await responsePromise
  expect(response.status()).toBe(200)
  const result = await response.json()
  expect(result.ok).toBe(true)
  expect(result.metadata_valid).toBe(true)
  expect(result.binary_valid).toBe(true)
  expect(result.sha256).toMatch(/^[a-f0-9]{64}$/)
  await expect(page.getByText('Чтение и запись работают')).toBeVisible()
  await expect(page.getByText(/SHA-256:\s*[a-f0-9]{64}/)).toBeVisible()
})
