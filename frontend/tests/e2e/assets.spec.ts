import { test, expect } from '@playwright/test'
import { readFile } from 'node:fs/promises'

/** Real browser + real backend + no fake network responses.
 * Assets are globally content-addressed and have no physical delete route.
 * Run ONLY with a disposable Stage 3 database/bucket.
 */
const token = process.env.IDM_E2E_TOKEN
const isolated = process.env.IDM_E2E_STAGE3_ISOLATED === '1'
const base = process.env.IDM_E2E_BASE_URL || 'http://127.0.0.1:5173'
const png = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAwAAAAJCAIAAACJ2loDAAAAGElEQVR4nGOUC8hjIASYCKoYVcTAwMAAACk1AO52Sa8BAAAAAElFTkSuQmCC',
  'base64',
)

test('Stage 3 React gallery uploads, previews, searches, zooms and downloads', async ({ page, request }) => {
  test.skip(!isolated, 'Only enable on a disposable database/bucket: global Asset blobs are persistent')
  if (!token) throw new Error('IDM_E2E_TOKEN is required')
  test.setTimeout(120_000)
  const suffix = Math.random().toString(36).slice(2, 11)
  const filename = `ui-image-${suffix}.png`
  const create = await request.post(`${base}/api/v1/projects`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { name: `Stage3 UI ${suffix}`, slug: `stage3-ui-${suffix}` },
  })
  expect(create.status()).toBe(201)
  const project = await create.json() as { id: string; revision: number }
  let secondaryProject: { id: string; revision: number } | null = null

  try {
    // Create the second project BEFORE rendering the UI: no mocked
    // provider data, and the native project selector must list both.
    const second = await request.post(`${base}/api/v1/projects`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { name: `Stage3 linked UI ${suffix}`, slug: `stage3-linked-ui-${suffix}` },
    })
    expect(second.status()).toBe(201)
    secondaryProject = await second.json() as { id: string; revision: number }

    await page.goto('/')
    await page.getByLabel('API Token').fill(token)
    await page.getByRole('button', { name: 'Подключиться' }).last().click()
    await page.getByRole('button', { name: 'Галерея', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Галерея изображений' })).toBeVisible()

    await page.getByLabel('Проект галереи').selectOption(project.id)
    await page.getByLabel('Файлы для загрузки').setInputFiles({
      name: filename, mimeType: 'image/png', buffer: png,
    })
    await expect(page.getByText('Изображение сохранено в проекте')).toBeVisible()
    const tile = page.getByRole('button', { name: `Просмотреть ${filename}` })
    await expect(tile).toBeVisible()
    await expect(tile.locator('img')).toBeVisible()
    await expect.poll(async () =>
      tile.locator('img').evaluate(image => (image as HTMLImageElement).naturalWidth),
    ).toBeGreaterThan(0)

    // The private preview must be fetched with the bearer token, never URL credentials.
    const imageRequest = await page.request.get(`${base}/api/v1/assets?project_id=${project.id}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    expect(imageRequest.status()).toBe(200)
    const imagePage = await imageRequest.json() as { items: { asset: { id: string } }[] }
    expect(imagePage.items.length).toBe(1)
    const assetId = imagePage.items[0].asset.id
    const protectedPreview = await page.request.get(`${base}/api/v1/assets/${assetId}/thumbnail`)
    expect(protectedPreview.status()).toBe(401)
    const deniedList = await request.get(
      `${base}/api/v1/projects/${project.id}/assets`, {
        headers: { Authorization: 'Bearer invalid-stage3-e2e-token' },
      },
    )
    expect(deniedList.status()).toBe(401)

    await tile.click()
    const dialog = page.getByRole('dialog', { name: `Просмотр ${filename}` })
    await expect(dialog).toBeVisible()
    await dialog.getByRole('button', { name: 'Увеличить масштаб' }).click()
    await expect(dialog.getByText('125%')).toBeVisible()
    await dialog.getByRole('button', { name: 'Сбросить масштаб' }).click()
    await expect(dialog.getByText('100%')).toBeVisible()
    const download = page.waitForEvent('download')
    await dialog.getByRole('button', { name: 'Скачать оригинал' }).click()
    const originalDownload = await download
    expect(originalDownload.suggestedFilename()).toBe(filename)
    const downloadedFile = await originalDownload.path()
    expect(downloadedFile).toBeTruthy()
    expect(await readFile(downloadedFile!)).toEqual(png)

    // A deliberately corrupted browser response must NEVER be published as
    // a download, even if its byte count equals the immutable Asset metadata.
    // This negative test deliberately substitutes transport bytes; all
    // positive flows above/below use the genuine isolated provider.
    const fileRoute = `**/api/v1/assets/${assetId}/file`
    const damaged = Buffer.from(png)
    damaged[damaged.length - 1] ^= 1
    await page.route(fileRoute, route => route.fulfill({
      status: 200, contentType: 'image/png', body: damaged,
    }))
    try {
      await dialog.getByRole('button', { name: 'Скачать оригинал' }).click()
      await expect(dialog.getByRole('alert')).toContainText('SHA-256 оригинала не совпадает с каталогом')
      await expect(dialog.getByRole('button', { name: 'Скачать оригинал' })).toBeEnabled()
    } finally {
      await page.unroute(fileRoute)
    }

    // Length mismatch is a distinct integrity error and cannot be excused
    // by an HTTP 200 response or a copied checksum response header.
    await page.route(fileRoute, route => route.fulfill({
      status: 200, contentType: 'image/png', body: Buffer.from('short'),
      headers: { 'X-Content-SHA256': 'tampered-untrusted-header' },
    }))
    try {
      await dialog.getByRole('button', { name: 'Скачать оригинал' }).click()
      await expect(dialog.getByRole('alert')).toContainText('Размер оригинала не совпадает с каталогом')
      await expect(dialog.getByRole('button', { name: 'Скачать оригинал' })).toBeEnabled()
    } finally {
      await page.unroute(fileRoute)
    }

    // Recover via the REAL backend and prove that a valid download still
    // produces exactly the original bytes after the two rejected responses.
    const validAgain = page.waitForEvent('download')
    await dialog.getByRole('button', { name: 'Скачать оригинал' }).click()
    const recoveredDownload = await validAgain
    const recoveredPath = await recoveredDownload.path()
    expect(recoveredPath).toBeTruthy()
    expect(await readFile(recoveredPath!)).toEqual(png)
    await dialog.getByRole('button', { name: 'Закрыть просмотр' }).click()

    await page.getByRole('textbox', { name: 'Поиск изображений' }).fill(filename)
    await page.getByRole('button', { name: 'Найти' }).click()
    await expect(tile).toBeVisible()
    await page.getByLabel('Формат изображений').selectOption('image/tiff')
    await expect(page.getByText('Изображений нет.', { exact: false })).toBeVisible()
    await page.getByLabel('Формат изображений').selectOption('image/png')
    await expect(tile).toBeVisible()

    await page.getByLabel('Файлы для загрузки').setInputFiles([
      { name: filename, mimeType: 'image/png', buffer: png },
      { name: `bad-${suffix}.png`, mimeType: 'image/png', buffer: Buffer.from('not an image') },
    ])
    await expect(page.getByText('Загружено: 1 · Ошибок: 1')).toBeVisible()
    await page.getByText('Результат загрузки по файлам').click()
    await expect(page.getByText(/INVALID_IMAGE/)).toBeVisible()

    // Repeating an exact image through the REAL React upload control must
    // not create another global SHA Asset or project membership.
    await page.getByLabel('Файлы для загрузки').setInputFiles({
      name: filename, mimeType: 'image/png', buffer: png,
    })
    await expect(page.getByText('Изображение уже привязано к проекту')).toBeVisible()
    const dedup = await request.get(
      `${base}/api/v1/projects/${project.id}/assets`, {
        headers: { Authorization: `Bearer ${token}` },
      },
    )
    expect(dedup.status()).toBe(200)
    const dedupPage = await dedup.json() as {
      total: number; items: { asset: { id: string } }[]
    }
    expect(dedupPage.total).toBe(1)
    expect(dedupPage.items[0].asset.id).toBe(assetId)

    // Cross-project link/unlink runs against the same provider. The actual
    // React project selector and gallery refresh must reflect membership,
    // with the immutable original still available from the first project.
    const linked = await request.post(
      `${base}/api/v1/projects/${secondaryProject.id}/assets/${assetId}`, {
        headers: { Authorization: `Bearer ${token}` },
        data: {},
      },
    )
    expect(linked.status()).toBe(201)
    expect((await linked.json() as { link_created: boolean }).link_created).toBe(true)
    await page.getByLabel('Проект галереи').selectOption(secondaryProject.id)
    await expect(tile).toBeVisible()
    const repeatLink = await request.post(
      `${base}/api/v1/projects/${secondaryProject.id}/assets/${assetId}`, {
        headers: { Authorization: `Bearer ${token}` }, data: {},
      },
    )
    expect(repeatLink.status()).toBe(200)
    const unlinked = await request.delete(
      `${base}/api/v1/projects/${secondaryProject.id}/assets/${assetId}`, {
        headers: { Authorization: `Bearer ${token}` },
      },
    )
    expect(unlinked.status()).toBe(204)
    await page.getByRole('button', { name: 'Обновить галерею' }).click()
    await expect(page.getByText('Изображений нет.', { exact: false })).toBeVisible()
    await page.getByLabel('Проект галереи').selectOption(project.id)
    await expect(tile).toBeVisible()

    // A controlled stalled *browser route* checks AbortController wiring.
    // It is not a real backend mid-transfer fault-injection acceptance test.
    const uploadGate: { current: (() => void) | null } = { current: null }
    const uploadRoute = `**/api/v1/projects/${project.id}/assets`
    await page.route(uploadRoute, async route => {
      if (route.request().method() !== 'POST') return route.continue()
      await new Promise<void>(resolve => { uploadGate.current = () => resolve() })
      try { await route.abort('failed') } catch { /* browser aborted first */ }
    })
    try {
      const heldUpload = page.waitForRequest(req =>
        req.method() === 'POST' && req.url().includes(`/projects/${project.id}/assets`))
      await page.getByLabel('Файлы для загрузки').setInputFiles({
        name: `cancel-${suffix}.png`, mimeType: 'image/png', buffer: png,
      })
      await heldUpload
      await page.getByRole('button', { name: 'Отменить загрузку' }).click()
      await expect(page.getByText('Передача отменена на клиенте.', { exact: false })).toBeVisible()
    } finally {
      uploadGate.current?.()
      await page.unroute(uploadRoute)
    }

    await tile.click()
    const abortDialog = page.getByRole('dialog', { name: `Просмотр ${filename}` })
    await expect(abortDialog.locator('img')).toBeVisible()
    await expect.poll(async () =>
      abortDialog.locator('img').evaluate(image => (image as HTMLImageElement).naturalWidth),
    ).toBeGreaterThan(0)
    const downloadGate: { current: (() => void) | null } = { current: null }
    const downloadRoute = `**/api/v1/assets/${assetId}/file`
    await page.route(downloadRoute, async route => {
      await new Promise<void>(resolve => { downloadGate.current = () => resolve() })
      try { await route.abort('failed') } catch { /* browser aborted first */ }
    })
    try {
      const heldDownload = page.waitForRequest(req =>
        req.method() === 'GET' && req.url().endsWith(`/assets/${assetId}/file`))
      await abortDialog.getByRole('button', { name: 'Скачать оригинал' }).click()
      await heldDownload
      await abortDialog.getByRole('button', { name: 'Отменить скачивание' }).click()
      await expect(abortDialog.getByText('Скачивание отменено на клиенте')).toBeVisible()
    } finally {
      downloadGate.current?.()
      await page.unroute(downloadRoute)
      await abortDialog.getByRole('button', { name: 'Закрыть просмотр' }).click()
    }
  } finally {
    // Delete the project link and project, leaving the globally deduplicated
    // original only in the *disposable* test bucket/database.
    const r = await request.get(`${base}/api/v1/projects/${project.id}/assets`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    if (r.ok()) {
      const body = await r.json() as { items: { asset: { id: string } }[] }
      for (const item of body.items) {
        await request.delete(`${base}/api/v1/projects/${project.id}/assets/${item.asset.id}`, {
          headers: { Authorization: `Bearer ${token}` },
        })
      }
    }
    await request.delete(`${base}/api/v1/projects/${project.id}`, {
      headers: { Authorization: `Bearer ${token}`, 'If-Match': `"rev-${project.revision}"` },
    })
    if (secondaryProject) {
      // The test cleans up only its own disposable project. Do not try to
      // delete global Asset blobs: they are owned by the isolated provider.
      await request.delete(`${base}/api/v1/projects/${secondaryProject.id}`, {
        headers: {
          Authorization: `Bearer ${token}`,
          'If-Match': `"rev-${secondaryProject.revision}"`,
        },
      })
    }
  }
})
