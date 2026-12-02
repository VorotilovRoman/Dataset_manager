import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { rectangle, moveBox, validGeometry } from '../../src/features/annotations/geometry'

const token = process.env.IDM_E2E_TOKEN
const isolated = process.env.IDM_E2E_STAGE3_ISOLATED === '1'
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAwAAAAJCAIAAACJ2loDAAAAGElEQVR4nGOUC8hjIASYCKoYVcTAwMAAACk1AO52Sa8BAAAAAElFTkSuQmCC', 'base64')

test('Stage 4 embedded annotation workspace', async ({ page, request }) => {
  test.skip(!isolated, 'Disposable provider only')
  if (!token) throw new Error('Missing isolated token')
  test.setTimeout(120_000)
  const headers = { Authorization: `Bearer ${token}` }
  const suffix = randomUUID().slice(0, 8)
  const name = `ann-${suffix}.png`
  const projectResponse = await request.post('/api/v1/projects', { headers, data: { name: `Annotation ${suffix}`, slug: `annotation-${suffix}` } })
  expect(projectResponse.status()).toBe(201)
  const project = await projectResponse.json()
  const classResponse = await request.post(`/api/v1/projects/${project.id}/classes`, { headers,
    data: { name: 'Defect', code: 'DEFECT', color_hex: '#FF0000', kind: 'both' } })
  expect(classResponse.status()).toBe(201)
  const cls = await classResponse.json()
  const upload = await request.post(`/api/v1/projects/${project.id}/assets`, { headers,
    multipart: { file: { name, mimeType: 'image/png', buffer: png } } })
  expect(upload.status()).toBe(201)
  const asset = (await upload.json()).asset
  expect(rectangle({x: 15, y: 10}, {x: -1, y: 1}, 12, 9)).toEqual({x:0,y:1,width:12,height:8})
  expect(moveBox({x:1,y:1,width:2,height:3}, 100, -100, 12, 9)).toEqual({x:10,y:0,width:2,height:3})
  expect(validGeometry({x:11,y:0,width:2,height:1},12,9)).toBe(false)

  await page.goto('/')
  await page.getByLabel('API Token').fill(token)
  await page.getByRole('button', { name: 'Подключиться' }).last().click()
  await page.getByRole('button', { name: 'Аннотации', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Аннотации' })).toBeVisible()
  await page.getByLabel('Проект аннотаций').selectOption(project.id)
  await page.getByRole('button', { name: name, exact: false }).click()
  const canvas = page.getByTestId('annotation-canvas')
  await expect(canvas).toBeVisible()
  await page.getByLabel('Имя набора').fill('Defects')
  await page.getByRole('button', { name: 'Создать набор' }).click()
  const label = page.getByRole('checkbox', { name: 'Defect', exact: true })
  await expect(label).toBeEnabled()
  await label.check()
  await page.getByLabel('Класс нового объекта').selectOption(cls.id)
  await page.getByRole('button', { name: 'BBox', exact: true }).click()
  const coords = await canvas.evaluate(el => {
    const m = (el as unknown as SVGSVGElement).getScreenCTM()!
    return [new DOMPoint(2,2).matrixTransform(m), new DOMPoint(7,6).matrixTransform(m)].map(p => ({x:p.x,y:p.y}))
  })
  await page.mouse.move(coords[1].x, coords[1].y)
  await page.mouse.down()
  await page.mouse.move(coords[0].x, coords[0].y, { steps: 8 })
  await page.mouse.up()
  await expect(page.getByLabel('width', { exact: true })).toBeVisible()
  await page.getByLabel('x', { exact: true }).fill('2')
  await page.getByLabel('y', { exact: true }).fill('2')
  await page.getByLabel('width', { exact: true }).fill('5')
  await page.getByLabel('height', { exact: true }).fill('4')
  await page.getByRole('button', { name: '+', exact: true }).click()
  await page.getByRole('button', { name: 'Fit', exact: true }).click()
  await page.getByRole('button', { name: 'Сохранить ревизию' }).click()
  await expect(page.getByRole('button', { name: 'Ревизия 1 · актуальная' })).toBeVisible()
  const sets = await (await request.get(`/api/v1/projects/${project.id}/assets/${asset.id}/annotation-sets`, { headers })).json()
  const set = sets.items[0]
  const revision = await (await request.get(`/api/v1/annotation-revisions/${set.latest_revision_id}`, { headers })).json()
  expect(revision.image_labels).toEqual([{ class_id: cls.id }])
  expect(revision.objects).toHaveLength(1)
  expect(revision.objects[0].geometry).toEqual({x:2,y:2,width:5,height:4})

  // A competing real write makes the editor's base stale. Never overwrite it silently.
  await expect(label).toBeEnabled()
  await label.uncheck()
  const competing = await request.post(`/api/v1/annotation-sets/${set.id}/revisions`, { headers, data: {
    base_revision_id: revision.id, operation_id: randomUUID(), image_labels: revision.image_labels, objects: revision.objects
  } })
  expect(competing.status()).toBe(201)
  await page.getByRole('button', { name: 'Сохранить ревизию' }).click()
  await expect(page.getByRole('status')).toContainText('черновик')
  await expect(label).not.toBeChecked()
  page.once('dialog', dialog => dialog.dismiss())
  await page.getByRole('button', { name: 'Галерея', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Аннотации' })).toBeVisible()
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: 'Отменить / обновить' }).click()
  await expect(page.getByRole('button', { name: 'Ревизия 2 · актуальная' })).toBeVisible()
  await page.getByRole('button', { name: 'Галерея', exact: true }).click()
  await page.getByLabel('Проект галереи').selectOption(project.id)
  await page.getByLabel('Состояние разметки в галерее').selectOption('empty')
  await expect(page.getByText('Изображений нет.', { exact: false })).toBeVisible()
  await page.getByLabel('Состояние разметки в галерее').selectOption('annotated')
  await page.getByLabel('Класс разметки в галерее').selectOption(cls.id)
  await expect(page.getByText('Разметка: Размечено · наборов 1')).toBeVisible()
  await page.getByRole('button', { name: 'Просмотреть ' + name }).click()
  await page.getByRole('button', { name: 'Разметить', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Аннотации' })).toBeVisible()
  await expect(page.getByTestId('annotation-canvas')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Ревизия 2 · актуальная' })).toBeVisible()
  await expect(label).toBeEnabled()
  // Deliver the real POST to the provider, then intentionally lose its browser response.
  const routePattern = '**/api/v1/annotation-sets/*/revisions'
  let dropped = 0
  let operation = ''
  const loseResponse = async (route: import('@playwright/test').Route) => {
    if (route.request().method() !== 'POST') { await route.continue(); return }
    operation = route.request().postDataJSON().operation_id
    const response = await route.fetch()
    expect(response.status()).toBe(201)
    dropped++
    await route.abort('connectionreset')
  }
  await label.uncheck()
  await page.route(routePattern, loseResponse)
  await page.getByRole('button', { name: 'Сохранить ревизию' }).click()
  await expect(page.getByRole('button', { name: 'Сверить сохранение' })).toBeEnabled()
  await page.unroute(routePattern, loseResponse)
  expect(dropped).toBe(1)
  const afterLoss = await (await request.get(`/api/v1/annotation-sets/${set.id}/revisions`, { headers })).json()
  expect(afterLoss.total).toBe(3)
  expect(afterLoss.items[0].operation_id).toBe(operation)
  await page.getByRole('button', { name: 'Сверить сохранение' }).click()
  await expect(page.getByRole('button', { name: 'Ревизия 3 · актуальная' })).toBeVisible()
  await expect(page.getByRole('status')).toContainText('Сохранение подтверждено')
  await expect(label).not.toBeChecked()

  // History must remain read-only; copy to the latest base only on explicit confirmation.
  await page.getByRole('button', { name: 'Ревизия 1', exact: true }).click()
  await expect(label).toBeDisabled()
  await expect(label).toBeChecked()
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: 'На основе актуальной ревизии' }).click()
  await page.getByRole('button', { name: 'Сохранить ревизию' }).click()
  await expect(page.getByRole('button', { name: 'Ревизия 4 · актуальная' })).toBeVisible()
  const originalRevision = await (await request.get(`/api/v1/annotation-revisions/${revision.id}`, { headers })).json()
  expect(originalRevision).toEqual(revision)
})
