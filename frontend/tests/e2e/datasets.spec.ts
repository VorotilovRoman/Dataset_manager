import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const token = process.env.IDM_E2E_TOKEN
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAwAAAAJCAIAAACJ2loDAAAAGElEQVR4nGOUC8hjIASYCKoYVcTAwMAAACk1AO52Sa8BAAAAAElFTkSuQmCC', 'base64')

test('Stage 5 embedded dataset workspace', async ({ page, request }) => {
  test.skip(process.env.IDM_E2E_STAGE3_ISOLATED !== '1', 'Disposable provider only')
  if (!token) throw new Error('Missing isolated token')
  test.setTimeout(120_000)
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
  await save(first.id)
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
})
