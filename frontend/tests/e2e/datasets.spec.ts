import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const token = process.env.IDM_E2E_TOKEN
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAwAAAAJCAIAAACJ2loDAAAAGElEQVR4nGOUC8hjIASYCKoYVcTAwMAAACk1AO52Sa8BAAAAAElFTkSuQmCC', 'base64')

// Insert a valid ancillary PNG text chunk before IEND to create a distinct SHA-256
// without depending on an external image or a decoder's tolerance of trailing bytes.
function distinctPng(value: string): Buffer {
  const payload = Buffer.concat([Buffer.from('tEXt'), Buffer.from('Fixture\0' + value)])
  let crc = 0xffffffff
  for (const b of payload) {
    crc ^= b
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0)
  }
  const length = Buffer.alloc(4)
  length.writeUInt32BE(payload.length - 4)
  const checksum = Buffer.alloc(4)
  checksum.writeUInt32BE((crc ^ 0xffffffff) >>> 0)
  return Buffer.concat([png.subarray(0, -12), length, payload, checksum, png.subarray(-12)])
}

test('Stage 5 embedded dataset workspace', async ({ page, request }) => {
  test.skip(process.env.IDM_E2E_STAGE3_ISOLATED !== '1', 'Disposable provider only')
  if (!token) throw new Error('Missing isolated token')
  test.setTimeout(180_000)
  page.setDefaultTimeout(10_000)
  const headers = { Authorization: 'Bearer ' + token }
  const suffix = randomUUID().slice(0,8)
  const name = 'ds-' + suffix + '.png'
  const p = await request.post('/api/v1/projects', { headers, data: { name: 'Dataset ' + suffix, slug: 'dataset-' + suffix } })
  expect(p.status()).toBe(201)
  const project = await p.json()
  const u = await request.post('/api/v1/projects/' + project.id + '/assets', { headers, multipart: { file: { name, mimeType: 'image/png', buffer: png } } })
  expect(u.status()).toBe(201)
  const asset = (await u.json()).asset
  const setResponse = await request.post('/api/v1/annotation-sets', { headers, data: { project_id: project.id, asset_id: asset.id, name: 'History', task_kind: 'mixed' } })
  expect(setResponse.status()).toBe(201)
  const set = await setResponse.json()
  const save = async (base_revision_id: string | null) => {
    const response = await request.post('/api/v1/annotation-sets/' + set.id + '/revisions', { headers, data: { base_revision_id, operation_id: randomUUID(), image_labels: [], objects: [] } })
    expect(response.status()).toBe(201)
    return response.json()
  }
  const first = await save(null)
  const latest = await save(first.id)
  await page.goto('/')
  await page.getByLabel('API Token').fill(token)
  await page.getByRole('button', { name: 'Подключиться' }).last().click()
  await page.getByRole('button', { name: 'Датасеты и версии', exact: true }).click()
  await page.getByLabel('Проект датасетов').selectOption(project.id)
  let prompt = 0
  const answer = async (dialog: import('@playwright/test').Dialog) => { await dialog.accept(prompt++ === 0 ? 'Dataset test ' + suffix : 'Test description') }
  page.on('dialog', answer)
  await page.getByRole('button', { name: 'Создать датасет' }).click()
  await expect(page.getByRole('button', { name: 'Создать черновик' })).toBeEnabled()
  page.off('dialog', answer)
  await page.getByRole('button', { name: 'Создать черновик' }).click()
  await page.getByRole('button', { name: 'Добавить ' + name }).click()
  await page.getByRole('button', { name: 'Закрепить разметку YOLO' }).click()
  await expect(page.getByRole('cell',{name:latest.id})).toBeVisible()
  await page.getByRole('button', { name: 'Добавить весь проект' }).click()
  await expect(page.getByRole('cell',{name:latest.id})).toHaveCount(1)
  page.once('dialog', d => d.dismiss())
  await page.getByRole('button', { name: 'Галерея', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Датасеты и версии' })).toBeVisible()
  await page.getByRole('button', { name: 'Выбрать ревизию' }).click()
  await page.getByLabel('Набор аннотаций').selectOption(set.id)
  await page.getByLabel('Историческая ревизия').selectOption(first.id)
  await page.getByRole('button', { name: 'Закрепить выбранное' }).click()
  await page.getByLabel('Split ' + asset.id).selectOption('train')
  await page.getByRole('button', { name: 'Сохранить состав' }).click()
  await expect(page.getByRole('button', { name: 'Валидировать' })).toBeEnabled()
  const versionSelector = page.getByRole('combobox', { name: 'Версия', exact: true })
  await expect(versionSelector).toBeVisible()
  await expect(versionSelector).toHaveValue(/^[0-9a-f-]{36}$/)
  const version = await versionSelector.inputValue()
  const url = '/api/v1/dataset-versions/' + version
  const items = await (await request.get(url + '/items', { headers })).json()
  expect(items.items).toEqual([{asset_id: asset.id, annotation_revision_id: first.id, split: 'train'}])
  await page.getByLabel('Seed (int64)').fill('9223372036854775807')
  await page.getByRole('button', { name: 'Авто split' }).click()
  await expect(page.getByText('seed 9223372036854775807', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Валидировать' }).click()
  await expect(page.getByRole('heading', { name: 'Проверка пройдена' })).toBeVisible()
  let operation = ''
  const pattern = '**/api/v1/dataset-versions/*/publish'
  const lose = async (route: import('@playwright/test').Route) => {
    operation = route.request().postDataJSON().operation_id
    const response = await route.fetch()
    expect(response.status()).toBe(200)
    await route.abort('connectionreset')
  }
  await page.route(pattern, lose)
  page.once('dialog', d => d.accept())
  await page.getByRole('button', { name: 'Опубликовать' }).click()
  await expect(page.getByRole('button', { name: 'Повторить публикацию' })).toBeEnabled()
  await page.unroute(pattern, lose)
  expect(operation).toMatch(/^[0-9a-f-]{36}$/)
  const published = await (await request.get(url, { headers })).json()
  expect(published.publication.operation_id).toBe(operation)
  await page.getByRole('button', { name: 'Сверить публикацию' }).click()
  await expect(page.getByRole('status')).toContainText('Публикация подтверждена')
  await expect(page.getByLabel('Split ' + asset.id)).toBeDisabled()
  await page.getByRole('button', { name: 'Создать черновик' }).click()
  await expect(page.getByRole('heading', { name: /Версия 2 · draft/ })).toBeVisible()
  await expect(versionSelector).not.toHaveValue(version)
  await expect(versionSelector).toHaveValue(/^[0-9a-f-]{36}$/)
  const next = await versionSelector.inputValue()
  expect(next).not.toBe(version)
  expect((await (await request.get('/api/v1/dataset-versions/' + next + '/items', { headers })).json()).items[0].annotation_revision_id).toBe(first.id)
  expect(await (await request.get(url, { headers })).json()).toEqual(published)

  // Remaining GUI paths on the same isolated real provider; no separate backend gate.
  const datasetSelector = page.getByRole('combobox', { name: 'Датасет', exact: true })
  const datasetId = await datasetSelector.inputValue()
  const nextUrl = '/api/v1/dataset-versions/' + next
  const current = async () => {
    const response = await request.get(nextUrl, { headers })
    expect(response.status()).toBe(200)
    return response.json()
  }
  const readItems = async () => {
    const response = await request.get(nextUrl + '/items', { headers })
    expect(response.status()).toBe(200)
    return (await response.json()).items
  }
  const saveUi = async () => {
    await page.getByRole('button', { name: 'Сохранить состав' }).click()
    await expect(page.getByRole('button', { name: 'Валидировать' })).toBeEnabled()
  }
  const refresh = page.getByRole('button', { name: 'Обновить / отменить изменения' })
  const firstSplit = page.getByLabel('Split ' + asset.id)
  const firstRow = page.getByRole('row').filter({ has: firstSplit })
  const validateUi = page.getByRole('button', { name: 'Валидировать' })
  const publishUi = page.getByRole('button', { name: 'Опубликовать' })
  const policy = page.getByRole('checkbox', { name: 'Разрешить неразмеченные (allow_unannotated)' })
  const setPin = async (revision: string | null) => {
    await firstRow.getByRole('button', { name: 'Выбрать ревизию' }).click()
    await expect(page.getByRole('button', { name: 'Закрепить выбранное' })).toBeDisabled()
    if (revision) await page.getByLabel('Набор аннотаций').selectOption(set.id)
    await page.getByLabel('Историческая ревизия').selectOption(revision ?? '__null__')
    await page.getByRole('button', { name: 'Закрепить выбранное' }).click()
  }

  prompt = 0
  const renamed = 'Renamed ' + suffix
  const change = async (dialog: import('@playwright/test').Dialog) => { await dialog.accept(prompt++ === 0 ? renamed : 'Updated description') }
  page.on('dialog', change)
  await page.getByRole('button', { name: 'Изменить датасет' }).click()
  await expect(datasetSelector.locator('option:checked')).toHaveText(renamed)
  page.off('dialog', change)
  const renamedRecord = await (await request.get('/api/v1/datasets/' + datasetId, { headers })).json()
  expect(renamedRecord.name).toBe(renamed)
  expect(renamedRecord.description).toBe('Updated description')

  const secondName = 'second-' + suffix + '.png'
  const secondBytes = distinctPng(suffix)
  const secondUpload = await request.post('/api/v1/projects/' + project.id + '/assets', { headers, multipart: { file: { name: secondName, mimeType: 'image/png', buffer: secondBytes } } })
  expect(secondUpload.status()).toBe(201)
  const second = (await secondUpload.json()).asset
  // Exercise actual gallery pagination, including an edited but unapplied search.
  for (let n = 0; n < 19; n++) {
    const upload = await request.post('/api/v1/projects/' + project.id + '/assets', { headers, multipart: {
      file: { name: 'page-' + n + '-' + suffix + '.png', mimeType: 'image/png', buffer: distinctPng(suffix + '-' + n) }
    } })
    expect(upload.status()).toBe(201)
  }
  const search = page.getByLabel('Поиск изображения')
  const find = page.getByRole('button', { name: 'Найти', exact: true })
  await search.fill('')
  await find.click()
  await expect(page.getByText('1–20 / 21', { exact: true })).toBeVisible()
  await search.fill('unapplied-' + suffix)
  await page.getByRole('button', { name: 'Следующие изображения' }).click()
  await expect(page.getByText('21–21 / 21', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Предыдущие изображения' }).click()
  await expect(page.getByText('1–20 / 21', { exact: true })).toBeVisible()

  // Hold a real gallery response, cancel the read and release it after the UI is idle.
  // A late response must not overwrite the last successfully loaded gallery.
  const galleryPattern = new RegExp('/projects/' + project.id + '/assets\\?')
  let release!: () => void
  let started!: () => void
  let settled!: () => void
  const held = new Promise<void>(resolve => { release = resolve })
  const began = new Promise<void>(resolve => { started = resolve })
  const finished = new Promise<void>(resolve => { settled = resolve })
  const delayed = async (route: import('@playwright/test').Route) => {
    try {
      const response = await route.fetch()
      started()
      await held
      await route.fulfill({ response }).catch(() => {})
    } finally { settled() }
  }
  await page.route(galleryPattern, delayed)
  try {
    await find.click()
    await began
    await page.getByRole('button', { name: 'Отменить чтение' }).click()
    await expect(page.getByRole('status')).toContainText('Чтение отменено')
  } finally { release(); await finished; await page.unroute(galleryPattern, delayed) }
  await expect(page.getByText('1–20 / 21', { exact: true })).toBeVisible()
  await page.getByLabel('Поиск изображения').fill(secondName)
  await page.getByRole('button', { name: 'Найти', exact: true }).click()
  await page.getByLabel('Выбрать ' + secondName).check()
  await page.getByRole('button', { name: 'Добавить выбранные (1)' }).click()
  await expect(page.locator('.dataset-thumb img')).toBeVisible()
  const secondSplit = page.getByLabel('Split ' + second.id)
  await secondSplit.selectOption('val')
  await setPin(null)
  await firstSplit.selectOption('train')
  await saveUi()
  expect((await readItems()).find((i: {asset_id: string}) => i.asset_id === asset.id).annotation_revision_id).toBeNull()
  await expect(policy).not.toBeChecked()
  await validateUi.click()
  await expect(page.getByRole('heading', { name: 'Есть блокирующие ошибки' })).toBeVisible()
  await expect(page.getByText(/error: UNANNOTATED_IMAGE/)).toHaveCount(2)
  await expect(publishUi).toBeDisabled()

  // Add a real class and a later revision; use its exact pinned counts, not latest/catalog inference.
  const clsResponse = await request.post('/api/v1/projects/' + project.id + '/classes', { headers, data: { name: 'Historical defect', code: 'DEFECT', color_hex: '#FF0000', kind: 'both' } })
  expect(clsResponse.status()).toBe(201)
  const cls = await clsResponse.json()
  const annotatedResponse = await request.post('/api/v1/annotation-sets/' + set.id + '/revisions', { headers, data: {
    base_revision_id: latest.id, operation_id: randomUUID(), image_labels: [{class_id: cls.id}],
    objects: [{id: randomUUID(), class_id: cls.id, kind: 'bbox', geometry: {x: 1, y: 1, width: 2, height: 2}}]
  } })
  expect(annotatedResponse.status()).toBe(201)
  const annotated = await annotatedResponse.json()
  await setPin(annotated.id)
  await saveUi()
  const statsTable = page.getByTestId('dataset-stats')
  const totals = async () => statsTable.getByRole('row').nth(1).getByRole('cell').allTextContents()
  expect(await totals()).toEqual(['Всего','2','1','0','1','1','1',String(asset.byte_size + second.byte_size)])
  await expect(page.getByTestId('dataset-class-stats')).toContainText(cls.id)
  await policy.check()
  await validateUi.click()
  await expect(page.getByRole('heading', { name: 'Проверка пройдена' })).toBeVisible()
  await expect(page.getByText(/warning: UNANNOTATED_IMAGE/)).toHaveCount(1)

  // Competing provider write: stale UI CAS must fail without overwriting it.
  await firstSplit.selectOption('test')
  const competingItems = await readItems()
  const competing = await request.put(nextUrl + '/items', { headers, data: { expected_revision: (await current()).revision, items: competingItems } })
  expect(competing.status()).toBe(200)
  await page.getByRole('button', { name: 'Сохранить состав' }).click()
  await expect(page.getByRole('alert')).toContainText('конфликт')
  expect(await readItems()).toEqual(competingItems)
  page.once('dialog', d => d.accept())
  await refresh.click()
  await expect(firstSplit).toHaveValue('train')
  await expect(validateUi).toBeEnabled()

  // Force one real item per HTTP page and change the real version after page 1.
  // The frontend must reject the mixed-revision result without exposing partial items.
  const itemPattern = new RegExp('/dataset-versions/' + next + '/items\\?')
  let injected = false
  const race = async (route: import('@playwright/test').Route) => {
    const target = new URL(route.request().url())
    if (route.request().method() !== 'GET' || target.searchParams.get('offset') !== '0' || injected) { await route.continue(); return }
    injected = true
    target.searchParams.set('limit', '1')
    const response = await route.fetch({ url: target.toString() })
    expect(response.status()).toBe(200)
    const part = await response.json()
    expect(part.items).toHaveLength(1)
    expect(part.total).toBe(2)
    const bump = await request.put(nextUrl + '/items', { headers, data: { expected_revision: part.revision, items: competingItems } })
    expect(bump.status()).toBe(200)
    await route.fulfill({ response })
  }
  await page.route(itemPattern, race)
  await refresh.click()
  await expect(page.getByRole('alert')).toContainText('конфликт')
  expect(injected).toBe(true)
  await page.unroute(itemPattern, race)
  await expect(page.getByRole('heading', { name: /Состав \(2\)/ })).toBeVisible()
  await refresh.click()
  await expect(validateUi).toBeEnabled()
  expect(await totals()).toEqual(['Всего','2','1','0','1','1','1',String(asset.byte_size + second.byte_size)])

  // Cancel a local removal, then actually remove/re-add without deleting the asset.
  const secondRow = page.getByRole('row').filter({ has: secondSplit })
  await secondRow.getByRole('button', { name: 'Исключить' }).click()
  page.once('dialog', d => d.accept())
  await refresh.click()
  await expect(secondSplit).toHaveValue('val')
  await secondRow.getByRole('button', { name: 'Исключить' }).click()
  await saveUi()
  expect(await readItems()).toHaveLength(1)
  expect((await request.get('/api/v1/assets/' + second.id, { headers })).status()).toBe(200)
  await page.getByRole('button', { name: 'Добавить ' + secondName }).click()
  await secondSplit.selectOption('val')
  await saveUi()
  await policy.check()
  await validateUi.click()
  await expect(publishUi).toBeEnabled()

  // Lose the response again, this time retry the exact same UUID and policy.
  let originalCommand: unknown
  let retryCommand: unknown
  const loseSecond = async (route: import('@playwright/test').Route) => {
    originalCommand = route.request().postDataJSON()
    const response = await route.fetch()
    expect(response.status()).toBe(200)
    await route.abort('connectionreset')
  }
  await page.route(pattern, loseSecond)
  page.once('dialog', d => d.accept())
  await publishUi.click()
  await expect(page.getByRole('button', { name: 'Повторить публикацию' })).toBeEnabled()
  await page.unroute(pattern, loseSecond)
  const captureRetry = async (route: import('@playwright/test').Route) => { retryCommand = route.request().postDataJSON(); await route.continue() }
  await page.route(pattern, captureRetry)
  await page.getByRole('button', { name: 'Повторить публикацию' }).click()
  await expect(page.getByRole('status')).toContainText('Публикация подтверждена')
  await page.unroute(pattern, captureRetry)
  expect(retryCommand).toEqual(originalCommand)
  const publishedNext = await current()
  expect(publishedNext.state).toBe('published')
  await expect(page.getByTestId('dataset-class-stats')).toContainText('Historical defect (DEFECT)')
  const renameClass = await request.patch('/api/v1/classes/' + cls.id, {
    headers: {...headers, 'If-Match': '"rev-' + cls.revision + '"'}, data: {name: 'Current defect name'}
  })
  expect(renameClass.status()).toBe(200)
  await refresh.click()
  await expect(page.getByRole('button', { name: 'Создать черновик' })).toBeEnabled()
  await expect(page.getByTestId('dataset-class-stats')).toContainText('Historical defect (DEFECT)')
  await expect(page.getByTestId('dataset-class-stats')).not.toContainText('Current defect name')
  await expect(firstSplit).toBeDisabled()
  page.once('dialog', d => d.accept())
  await page.getByRole('button', { name: 'Архивировать', exact: true }).click()
  await expect(datasetSelector.locator('option:checked')).toHaveText(renamed + ' (архив)')
  await expect(page.getByRole('button', { name: 'Создать черновик' })).toBeDisabled()
  await expect(page.getByTestId('dataset-class-stats')).toContainText('Historical defect (DEFECT)')
  expect(await current()).toEqual(publishedNext)
  await versionSelector.selectOption(version)
  await expect(page.getByRole('heading', { name: /Версия 1 · published/ })).toBeVisible()
  expect(await (await request.get(url, { headers })).json()).toEqual(published)
  const otherResponse = await request.post('/api/v1/projects', { headers, data: {name: 'Other ' + suffix, slug: 'other-' + suffix} })
  expect(otherResponse.status()).toBe(201)
  // The project list is loaded on entry, so re-enter before selecting the new project.
  const other = await otherResponse.json()
  await page.getByRole('button', {name: 'Галерея', exact: true}).click()
  await page.getByRole('button', {name: 'Датасеты и версии', exact: true}).click()
  const projectSelector = page.getByLabel('Проект датасетов')
  const archivedFilter = page.getByRole('checkbox', {name: 'Показать архивные'})
  await projectSelector.selectOption(other.id)
  // Controlled selectors commit only after the REST read succeeds. An empty
  // list before the request completes is not proof that the switch finished.
  await expect(projectSelector).toHaveValue(other.id)
  await expect(datasetSelector).toBeEnabled()
  await expect(versionSelector).toHaveCount(0)
  await expect(datasetSelector.locator('option')).toHaveCount(1)
  await expect(archivedFilter).not.toBeChecked()
  await projectSelector.selectOption(project.id)
  await expect(projectSelector).toHaveValue(project.id)
  await expect(datasetSelector).toBeEnabled()
  await expect(datasetSelector.locator('option')).toHaveCount(1)
  // check() checks the state immediately after the click, but the checkbox
  // commits its controlled value only after the server response. Use a real
  // click followed by retrying assertions for both state and actual results.
  await archivedFilter.click()
  await expect(archivedFilter).toBeChecked()
  await expect(archivedFilter).toBeEnabled()
  await expect(datasetSelector.locator('option')).toHaveCount(2)
  await expect(datasetSelector.locator('option').filter({hasText: renamed + ' (архив)'})).toHaveCount(1)
  await projectSelector.selectOption(other.id)
  await expect(projectSelector).toHaveValue(other.id)
  await expect(datasetSelector).toBeEnabled()
  await expect(archivedFilter).toBeChecked()
  await expect(datasetSelector.locator('option')).toHaveCount(1)
  await projectSelector.selectOption(project.id)
  await expect(projectSelector).toHaveValue(project.id)
  await expect(datasetSelector).toBeEnabled()
  await expect(datasetSelector.locator('option')).toHaveCount(2)
  await datasetSelector.selectOption(datasetId)
  await expect(page.getByRole('heading', { name: /Версия [12] · published/ })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Создать черновик' })).toBeDisabled()
  // Fresh browser document, no workspace state carried over. Re-read server
  // history; this does not claim persistence of an unconfirmed client UUID.
  await page.reload()
  const connect = page.getByRole('button', { name: 'Подключиться' }).last()
  if (await connect.isVisible()) {
    await page.getByLabel('API Token').fill(token)
    await connect.click()
  }
  await page.getByRole('button', { name: 'Датасеты и версии', exact: true }).click()
  await projectSelector.selectOption(project.id)
  await expect(datasetSelector).toBeEnabled()
  if (!(await archivedFilter.isChecked())) await archivedFilter.click()
  await expect(datasetSelector.locator('option').filter({hasText: renamed + ' (архив)'})).toHaveCount(1)
  await datasetSelector.selectOption(datasetId)
  await versionSelector.selectOption(next)
  // A re-read of the already selected version leaves the old heading visible.
  // Navigation is guarded until that request finishes.
  await expect(versionSelector).toBeEnabled()
  await expect(versionSelector).toHaveValue(next)
  await expect(page.getByRole('heading', { name: /Версия 2 · published/ })).toBeVisible()
  await expect(page.getByTestId('dataset-class-stats')).toContainText('Historical defect (DEFECT)')
  await expect(page.getByRole('button', { name: 'Создать черновик' })).toBeDisabled()
  expect(await current()).toEqual(publishedNext)
  expect(await (await request.get(url, { headers })).json()).toEqual(published)

  await page.getByRole('button', { name: 'Аннотации', exact:true }).click()
  await expect(page.getByLabel('Проект аннотаций')).toBeVisible()
  await page.getByRole('button', { name: 'Помощь по разделу' }).click()
  await expect(page.getByRole('dialog')).toContainText('Открыть серию')
  await page.keyboard.press('Escape')
  await page.getByLabel('Проект аннотаций').selectOption(project.id)
  const picks = page.getByRole('checkbox',{name:/^В серию /})
  await picks.nth(0).check()
  await picks.nth(1).check()
  await page.getByLabel('Имя набора').fill('Batch')
  const series = page.getByRole('button',{name:'Открыть серию (2)'})
  await series.click()
  const chosen = page.getByLabel('Набор разметки',{exact:true})
  await expect(chosen.locator('option:checked')).toHaveText('Batch')
  const one = await chosen.inputValue()
  await page.getByRole('button',{name:'Далее →'}).click()
  await expect(chosen).not.toHaveValue(one)
  await expect(chosen.locator('option:checked')).toHaveText('Batch')
  await series.click()
  await expect(chosen).toHaveValue(one)
  await expect(chosen.locator('option',{hasText:'Batch'})).toHaveCount(1)
})
