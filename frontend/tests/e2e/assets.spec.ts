import { test, expect } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { deflateSync } from 'node:zlib'
import { createHash } from 'node:crypto'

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

/** A valid, deterministic ~0.75 MiB RGB PNG. Random-looking pixels
 * defeat compression: the browser must receive several real TCP chunks.
 * The test never touches project/user datasets and requires a disposable
 * provider asserted by the enclosing Stage 3 runner.
 */
function pngChunk(kind: string, body: Buffer): Buffer {
  const tag = Buffer.from(kind, 'ascii')
  const size = Buffer.alloc(4)
  size.writeUInt32BE(body.length)
  const bytes = Buffer.concat([tag, body])
  let crc = 0xffffffff
  for (const byte of bytes) {
    crc ^= byte
    for (let bit = 0; bit < 8; bit++) {
      crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0)
    }
  }
  const checksum = Buffer.alloc(4)
  checksum.writeUInt32BE((crc ^ 0xffffffff) >>> 0)
  return Buffer.concat([size, bytes, checksum])
}

function physicalTransferPng(seed = 0x13579bdf, width = 512, height = 512): Buffer {
  // Keep the random patch fixed so the full-size portrait also transfers ~0.75 MiB.
  const scanlines = Buffer.alloc(height * (1 + width * 3))
  let state = seed
  for (let y = 0; y < 512; y++) {
    const row = y * (1 + width * 3)
    for (let i = 0; i < 512 * 3; i++) {
      state ^= state << 13
      state ^= state >>> 17
      state ^= state << 5
      scanlines[row + i + 1] = state & 255
    }
  }
  const header = Buffer.alloc(13)
  header.writeUInt32BE(width, 0)
  header.writeUInt32BE(height, 4)
  header[8] = 8 // 8 bit
  header[9] = 2 // RGB
  return Buffer.concat([
    Buffer.from('89504e470d0a1a0a', 'hex'),
    pngChunk('IHDR', header),
    pngChunk('IDAT', deflateSync(scanlines, { level: 1 })),
    pngChunk('IEND', Buffer.alloc(0)),
  ])
}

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

  let failed = false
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
    await page.getByLabel('Дата с (UTC)').fill('2099-01-01')
    await expect(page.getByText('Изображений нет.', { exact: false })).toBeVisible()
    await page.getByLabel('Дата с (UTC)').fill('')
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
    await tile.click()
    const membershipDialog = page.getByRole('dialog', { name: `Просмотр ${filename}` })
    await membershipDialog.getByLabel('Добавить в проект').selectOption(secondaryProject.id)
    await membershipDialog.getByRole('button', { name: 'Привязать изображение' }).click()
    await expect(membershipDialog.getByRole('button', { name: `Отвязать от Stage3 linked UI ${suffix}` })).toBeVisible()
    await membershipDialog.getByText('Пользовательское описание', { exact: true }).click()
    await membershipDialog.getByLabel('Описание изображения').fill('Closeout React description')
    await membershipDialog.getByRole('button', { name: 'Сохранить описание' }).click()
    await expect(membershipDialog.getByText('Описание сохранено', { exact: true })).toBeVisible()
    await membershipDialog.getByRole('button', { name: 'Проверить целостность' }).click()
    await expect(membershipDialog.getByText('Проверка оригинала и миниатюры пройдена')).toBeVisible()
    await membershipDialog.getByRole('button', { name: 'Закрыть просмотр' }).click()
    await page.getByLabel('Проект галереи').selectOption(secondaryProject.id)
    await expect(tile).toBeVisible()
    const repeatLink = await request.post(
      `${base}/api/v1/projects/${secondaryProject.id}/assets/${assetId}`, {
        headers: { Authorization: `Bearer ${token}` }, data: {},
      },
    )
    expect(repeatLink.status()).toBe(200)
    await tile.click()
    const detachDialog = page.getByRole('dialog', { name: `Просмотр ${filename}` })
    page.once('dialog', prompt => prompt.accept())
    await detachDialog.getByRole('button', { name: `Отвязать от Stage3 linked UI ${suffix}` }).click()
    await expect(detachDialog.getByRole('button', { name: `Отвязать от Stage3 linked UI ${suffix}` })).toHaveCount(0)
    await detachDialog.getByRole('button', { name: 'Закрыть просмотр' }).click()
    await expect(page.getByText('Изображений нет.', { exact: false })).toBeVisible()
    await page.getByLabel('Проект галереи').selectOption(project.id)
    await expect(tile).toBeVisible()

    // Earlier search tests select the FIRST image by filename. Restore
    // an unfiltered gallery before exercising a SECOND, differently named
    // image. Otherwise its upload succeeds but the active q= filter hides
    // its tile, causing a false E2E failure before the TCP test starts.
    await page.getByRole('textbox', { name: 'Поиск изображений' }).fill('')
    await page.getByRole('button', { name: 'Найти' }).click()
    await page.getByLabel('Формат изображений').selectOption('image/png')
    await expect(page.getByRole('textbox', { name: 'Поиск изображений' })).toHaveValue('')
    await expect(tile).toBeVisible()

    // A distinct non-compressible PNG exercises PHYSICAL browser I/O.
    // Unlike the route-mocked AbortController tests below, this download
    // travels from the live isolated provider via its backend and Vite.
    // Chromium throttles the actual connection, CDP observes response body
    // bytes, and the user-facing Cancel button interrupts the in-flight GET.
    const largePng = physicalTransferPng(undefined, 1812, 2280)
    expect(largePng.length).toBeGreaterThan(700 * 1024)
    const largeName = `real-tcp-cancel-${suffix}.png`
    await page.getByLabel('Файлы для загрузки').setInputFiles({
      name: largeName, mimeType: 'image/png', buffer: largePng,
    })
    await expect(page.getByText('Изображение сохранено в проекте')).toBeVisible()

    // Prove provider committed the second file independently of React
    // rendering. If the UI later fails, distinguish a query/filter error
    // from upload or database integrity failure.
    const largePageResponse = await request.get(
      `${base}/api/v1/projects/${project.id}/assets`, {
        headers: { Authorization: `Bearer ${token}` },
      },
    )
    expect(largePageResponse.status()).toBe(200)
    const largePage = await largePageResponse.json() as {
      items: { asset: { id: string; original_filename: string } }[]
    }
    expect(largePage.items).toHaveLength(2)
    const largeId = largePage.items.find(
      item => item.asset.original_filename === largeName,
    )?.asset.id
    expect(largeId).toBeTruthy()

    const largeTile = page.getByRole('button', { name: `Просмотреть ${largeName}` })
    await expect(page.locator('.gallery-grid .gallery-tile')).toHaveCount(2)
    await expect(largeTile).toBeVisible()
    await largeTile.click()
    const largeDialog = page.getByRole('dialog', { name: `Просмотр ${largeName}` })
    // Viewer may fetch the original for display; do so BEFORE throttling.
    await expect.poll(async () => largeDialog.locator('img').evaluate(
      element => (element as HTMLImageElement).naturalWidth,
    )).toBe(1812)
    const originalViewport = page.viewportSize()!
    const stage = largeDialog.locator('.gallery-image-stage')
    const preview = largeDialog.locator('img')
    for (const [width,height] of [[2048,1024],[1366,668],[390,750]]) {
      await page.setViewportSize({width,height})
      const { bounds, image } = await stage.evaluate(el => ({
        bounds: el.getBoundingClientRect().toJSON(),
        image: el.querySelector('img')!.getBoundingClientRect().toJSON(),
      }))
      expect(bounds.height).toBeGreaterThan(height * .35)
      expect(image.width).toBeCloseTo(Math.min(bounds.width, bounds.height * 1812 / 2280), 0)
      expect(image.height).toBeCloseTo(image.width * 2280 / 1812, 0)
      expect(image.x + image.width / 2).toBeCloseTo(bounds.x + bounds.width / 2, 0)
      expect(image.y + image.height / 2).toBeCloseTo(bounds.y + bounds.height / 2, 0)
      expect(await largeDialog.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    }
    await page.setViewportSize(originalViewport)
    const fitted = (await preview.boundingBox())!
    const x = fitted.x + fitted.width / 4, y = fitted.y + fitted.height / 4
    await page.mouse.move(x,y)
    await page.mouse.wheel(0,-100)
    await expect(largeDialog.getByText('125%')).toBeVisible()
    const enlarged = (await preview.boundingBox())!
    expect(Math.abs(enlarged.x + enlarged.width / 4 - x)).toBeLessThan(1)
    expect(Math.abs(enlarged.y + enlarged.height / 4 - y)).toBeLessThan(1)
    await page.mouse.down()
    await page.mouse.move(x+40,y+30)
    await page.mouse.up()
    await expect.poll(async () => (await preview.boundingBox())!.x).toBeCloseTo(enlarged.x+40,0)
    await page.mouse.click(x,y,{button:'middle'})
    await expect(largeDialog.getByText('100%')).toBeVisible()
    expect(await preview.boundingBox()).toEqual(fitted)

    const cdp = await page.context().newCDPSession(page)
    const realPath = `/api/v1/assets/${largeId}/file`
    // Browser-side telemetry observes a CLONE of the real Fetch response.
    // The application still receives its original Response and verifies
    // SHA-256 itself. No page.route interception or fulfilled fake bytes.
    // Chrome's CDP Network.dataReceived is not guaranteed to emit events
    // for each streamed Fetch chunk under network emulation on Windows.
    // Requiring ONLY CDP dataReceived previously timed out without
    // proving whether the real Fetch body had arrived at the browser.
    await page.evaluate((target) => {
      const targetWindow = window as Window & {
        __stage3OriginalFetch?: typeof window.fetch
        __stage3Progress?: {
          requests: number; headers: number; bytes: number; readErrors: number
        }
      }
      const nativeFetch = window.fetch.bind(window)
      const progress = { requests: 0, headers: 0, bytes: 0, readErrors: 0 }
      targetWindow.__stage3OriginalFetch = nativeFetch
      targetWindow.__stage3Progress = progress
      window.fetch = (...args: Parameters<typeof fetch>) => {
        const input = args[0]
        const url = typeof input === 'string' ? input
          : input instanceof URL ? input.href : input.url
        const matched = new URL(url, window.location.href).pathname === target
        if (matched) progress.requests++
        return nativeFetch(...args).then(response => {
          if (matched) {
            progress.headers++
            const observer = response.clone().body?.getReader()
            if (observer) {
              void (async () => {
                try {
                  while (true) {
                    const { done, value } = await observer.read()
                    if (done) break
                    progress.bytes += value?.byteLength ?? 0
                  }
                } catch {
                  progress.readErrors++
                } finally {
                  observer.releaseLock()
                }
              })()
            }
          }
          return response
        })
      }
    }, realPath)
    let downloadRequestId: string | null = null
    let observedBodyBytes = 0
    let completedBeforeCancel = false
    let abortedAtNetwork = false
    let releaseNetworkAborted: (() => void) | undefined
    const networkAborted = new Promise<void>(resolve => {
      releaseNetworkAborted = resolve
    })
    const onRealRequest = (event: {
      requestId: string; request: { url: string }
    }) => {
      if (new URL(event.request.url).pathname === realPath) downloadRequestId = event.requestId
    }
    const onRealBytes = (event: { requestId: string; dataLength: number }) => {
      if (event.requestId !== downloadRequestId) return
      observedBodyBytes += event.dataLength
    }
    const onRealFinished = (event: { requestId: string }) => {
      if (event.requestId === downloadRequestId) completedBeforeCancel = true
    }
    const onRealFailed = (event: { requestId: string }) => {
      if (event.requestId !== downloadRequestId) return
      abortedAtNetwork = true
      releaseNetworkAborted?.()
    }
    cdp.on('Network.requestWillBeSent', onRealRequest)
    cdp.on('Network.dataReceived', onRealBytes)
    cdp.on('Network.loadingFinished', onRealFinished)
    cdp.on('Network.loadingFailed', onRealFailed)
    try {
      await cdp.send('Network.enable')
      // The viewer already fetched this URL, but the negative test must
      // contact the real backend again instead of using an HTTP cache hit.
      await cdp.send('Network.setCacheDisabled', { cacheDisabled: true })
      await cdp.send('Network.emulateNetworkConditions', {
        offline: false, latency: 0,
        downloadThroughput: 32 * 1024,
        uploadThroughput: -1,
      })
      await largeDialog.getByRole('button', { name: 'Скачать оригинал' }).click()
      // Inspect actual Fetch bytes AND CDP network bytes. The second
      // observer is independent of when Chromium flushes dataReceived.
      let browserProgress = { requests: 0, headers: 0, bytes: 0, readErrors: 0 }
      try {
        await expect.poll(async () => {
          browserProgress = await page.evaluate(() =>
            (window as Window & {
              __stage3Progress: typeof browserProgress
            }).__stage3Progress)
          return Math.max(browserProgress.bytes, observedBodyBytes)
        }, { timeout: 20_000, intervals: [100, 250, 500] }).toBeGreaterThanOrEqual(16 * 1024)
      } catch {
        const message = await largeDialog.locator('[role="alert"]').allTextContents()
        throw new Error(
          'Live Fetch partial original not observed: ' +
          JSON.stringify({
            expectedPath: realPath, trackedRequest: Boolean(downloadRequestId),
            cdpBytes: observedBodyBytes, appFetch: browserProgress,
            completedBeforeCancel, messages: message,
          }),
        )
      }
      expect(downloadRequestId).toBeTruthy()
      expect(browserProgress.requests).toBeGreaterThanOrEqual(1)
      expect(browserProgress.headers).toBeGreaterThanOrEqual(1)
      expect(Math.max(observedBodyBytes, browserProgress.bytes)).toBeLessThan(largePng.length)
      expect(completedBeforeCancel).toBe(false)
      await largeDialog.getByRole('button', { name: 'Отменить скачивание' }).click()
      await expect(largeDialog.getByText('Скачивание отменено на клиенте')).toBeVisible()
      let abortTimer: ReturnType<typeof setTimeout> | undefined
      try {
        await Promise.race([
          networkAborted,
          new Promise<never>((_, reject) => {
            abortTimer = setTimeout(() => reject(new Error(
              'Chromium did not terminate the in-flight HTTP GET after UI Cancel: ' +
              JSON.stringify({
                trackedRequest: Boolean(downloadRequestId),
                cdpBytes: observedBodyBytes, browserBytes: browserProgress.bytes,
                completedBeforeCancel, abortedAtNetwork,
              }))), 10_000)
          }),
        ])
      } finally {
        if (abortTimer) clearTimeout(abortTimer)
      }
      expect(abortedAtNetwork).toBe(true)
      expect(completedBeforeCancel).toBe(false)
      console.log(`[STAGE3-I REACT TCP] ${process.env.IDM_E2E_PROFILE}: ` +
        `real browser Fetch body ${browserProgress.bytes} bytes, CDP body ${observedBodyBytes} bytes, network abort PASS`)
    } finally {
      cdp.removeListener('Network.requestWillBeSent', onRealRequest)
      cdp.removeListener('Network.dataReceived', onRealBytes)
      cdp.removeListener('Network.loadingFinished', onRealFinished)
      cdp.removeListener('Network.loadingFailed', onRealFailed)
      await cdp.send('Network.emulateNetworkConditions', {
        offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1,
      })
      await cdp.send('Network.setCacheDisabled', { cacheDisabled: false })
      await cdp.detach()
      await page.evaluate(() => {
        const tracked = window as Window & {
          __stage3OriginalFetch?: typeof window.fetch
          __stage3Progress?: object
        }
        if (tracked.__stage3OriginalFetch) {
          window.fetch = tracked.__stage3OriginalFetch
          delete tracked.__stage3OriginalFetch
        }
        delete tracked.__stage3Progress
      })
    }

    // No route interception is installed here. Download the same bytes after
    // user cancellation and verify full payload + application SHA checks.
    const recoveredPhysical = page.waitForEvent('download')
    await largeDialog.getByRole('button', { name: 'Скачать оригинал' }).click()
    const recoveredPhysicalFile = await recoveredPhysical
    const recoveredPhysicalPath = await recoveredPhysicalFile.path()
    expect(recoveredPhysicalPath).toBeTruthy()
    expect(await readFile(recoveredPhysicalPath!)).toEqual(largePng)
    await largeDialog.getByRole('button', { name: 'Закрыть просмотр' }).click()
    console.log(`[STAGE3-I REACT TCP] ${process.env.IDM_E2E_PROFILE}: ` +
      'physical browser Cancel and byte-exact recovery PASS')

    // Physical Chromium POST interruption. Unlike page.route below, this
    // sends the FULL genuine FormData to the disposable backend via Vite.
    // CDP slows outgoing bytes, proves that the upload request and HTTP
    // headers entered Chromium's network pipeline, then observes a real
    // loadingFailed after the USER presses Cancel. CDP does not report
    // partial POST body bytes, so we never claim an exact server receive
    // count. The backend can still commit if cancellation races completion.
    const physicalPost = physicalTransferPng(0x2468ace1)
    expect(physicalPost.length).toBeGreaterThan(700 * 1024)
    const physicalPostName = `physical-post-cancel-${suffix}.png`
    const physicalPostHash = createHash('sha256').update(physicalPost).digest('hex')
    const physicalPostPath = `/api/v1/projects/${project.id}/assets`
    const uploadCdp = await page.context().newCDPSession(page)
    const extraHeaders = new Set<string>()
    let uploadRequestId: string | null = null
    let uploadFailed = false
    let uploadFinished = false
    let uploadResponded = false
    let uploadErrorText = ''
    const onPostRequest = (event: {
      requestId: string; request: { url: string; method: string }
    }) => {
      if (event.request.method === 'POST' &&
          new URL(event.request.url).pathname === physicalPostPath) {
        uploadRequestId = event.requestId
      }
    }
    const onPostHeaders = (event: { requestId: string }) => {
      extraHeaders.add(event.requestId)
    }
    const onPostFailed = (event: { requestId: string; errorText: string }) => {
      if (event.requestId !== uploadRequestId) return
      uploadFailed = true
      uploadErrorText = event.errorText
    }
    const onPostFinished = (event: { requestId: string }) => {
      if (event.requestId === uploadRequestId) uploadFinished = true
    }
    const onPostResponse = (event: { requestId: string }) => {
      if (event.requestId === uploadRequestId) uploadResponded = true
    }
    uploadCdp.on('Network.requestWillBeSent', onPostRequest)
    uploadCdp.on('Network.requestWillBeSentExtraInfo', onPostHeaders)
    uploadCdp.on('Network.loadingFailed', onPostFailed)
    uploadCdp.on('Network.loadingFinished', onPostFinished)
    uploadCdp.on('Network.responseReceived', onPostResponse)
    try {
      await uploadCdp.send('Network.enable')
      await uploadCdp.send('Network.setCacheDisabled', { cacheDisabled: true })
      await uploadCdp.send('Network.emulateNetworkConditions', {
        offline: false, latency: 0,
        downloadThroughput: -1, uploadThroughput: 16 * 1024,
      })
      await page.getByLabel('Файлы для загрузки').setInputFiles({
        name: physicalPostName, mimeType: 'image/png', buffer: physicalPost,
      })
      await expect(page.getByRole('button', { name: 'Отменить загрузку' })).toBeVisible()
      try {
        await expect.poll(() =>
          uploadRequestId !== null && extraHeaders.has(uploadRequestId),
        { timeout: 10_000, intervals: [100, 250, 500] }).toBe(true)
      } catch {
        throw new Error('Live POST network headers not confirmed: ' +
          JSON.stringify({
            requestSeen: uploadRequestId !== null,
            headersSeen: uploadRequestId !== null && extraHeaders.has(uploadRequestId),
            finished: uploadFinished, responded: uploadResponded,
          }))
      }
      expect(uploadFinished).toBe(false)
      expect(uploadResponded).toBe(false)
      // Upload throttling makes completion impossible at this point for
      // the 750KiB body. Do not confuse request started with body ACK.
      await page.getByRole('button', { name: 'Отменить загрузку' }).click()
      await expect(page.getByText('Передача отменена на клиенте.', { exact: false })).toBeVisible()
      await expect.poll(() => uploadFailed, { timeout: 10_000 }).toBe(true)
      expect(uploadFinished).toBe(false)
      console.log(`[STAGE3-I REACT POST TCP] ${process.env.IDM_E2E_PROFILE}: ` +
        `genuine network POST headers observed, UI Cancel, ${uploadErrorText}, network abort PASS`)
    } finally {
      uploadCdp.removeListener('Network.requestWillBeSent', onPostRequest)
      uploadCdp.removeListener('Network.requestWillBeSentExtraInfo', onPostHeaders)
      uploadCdp.removeListener('Network.loadingFailed', onPostFailed)
      uploadCdp.removeListener('Network.loadingFinished', onPostFinished)
      uploadCdp.removeListener('Network.responseReceived', onPostResponse)
      await uploadCdp.send('Network.emulateNetworkConditions', {
        offline: false, latency: 0,
        downloadThroughput: -1, uploadThroughput: -1,
      })
      await uploadCdp.send('Network.setCacheDisabled', { cacheDisabled: false })
      await uploadCdp.detach()
    }

    // Abort is not rollback. Reconcile immutable catalog records rather than
    // claiming the upload did not commit; either outcome is acceptable if
    // the resulting Asset, when present, has the exact original SHA/size.
    // Check twice to detect a late server-side commit after UI completion.
    type ReconcileItem = {
      asset: { id: string; original_filename: string; byte_size: number; sha256: string }
    }
    const reconcilePhysicalPost = async () => {
      const result = await request.get(
        `${base}/api/v1/projects/${project.id}/assets?limit=100`, {
          headers: { Authorization: `Bearer ${token}` },
        },
      )
      expect(result.status()).toBe(200)
      const listing = await result.json() as { items: ReconcileItem[] }
      const matching = listing.items.filter(item =>
        item.asset.original_filename === physicalPostName)
      expect(matching.length).toBeLessThanOrEqual(1)
      if (matching.length) {
        expect(matching[0].asset.sha256).toBe(physicalPostHash)
        expect(matching[0].asset.byte_size).toBe(physicalPost.length)
      }
      return matching.length
    }
    await reconcilePhysicalPost()
    await page.waitForTimeout(600)
    const postReconciledCount = await reconcilePhysicalPost()
    await page.getByRole('button', { name: 'Обновить галерею' }).click()
    await expect(tile).toBeVisible()
    console.log(`[STAGE3-I REACT POST TCP] ${process.env.IDM_E2E_PROFILE}: ` +
      `catalog reconciliation PASS; committed_membership=${postReconciledCount}`)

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
  } catch (error) {
    failed = true
    throw error
  } finally {
    try {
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
    } catch (cleanupError) {
      if (!failed) throw cleanupError
      // Preserve the first failure and never log a request with its bearer token.
      console.warn('Gallery project cleanup also failed on the disposable provider')
    }
  }
})
