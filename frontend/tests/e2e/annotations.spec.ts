import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { rectangle, moveBox, validGeometry } from '../../src/features/annotations/geometry'

const token = process.env.IDM_E2E_TOKEN
const isolated = process.env.IDM_E2E_STAGE3_ISOLATED === '1'
const scaled = process.env.IDM_STAGE4_VERIFY_SCALE === '1'
test.use({ deviceScaleFactor: scaled ? 1.25 : 1 })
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
  expect(await page.evaluate(()=>window.devicePixelRatio)).toBeCloseTo(scaled ? 1.25 : 1, 2)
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
  await expect(canvas.locator('[data-resize]')).toHaveCount(4)
  await page.mouse.move(coords[0].x, coords[0].y)
  await page.mouse.wheel(0,-100)
  await expect.poll(() => canvas.evaluate(el => (el as SVGSVGElement).viewBox.baseVal.width)).toBeCloseTo(9.6)
  const anchored = await canvas.evaluate(el => {
    const p = new DOMPoint(2,2).matrixTransform((el as SVGSVGElement).getScreenCTM()!)
    return {x:p.x,y:p.y}
  })
  expect(Math.abs(anchored.x-coords[0].x)).toBeLessThan(2)
  expect(Math.abs(anchored.y-coords[0].y)).toBeLessThan(2)
  await page.mouse.click(coords[0].x,coords[0].y,{button:'middle'})
  await expect(canvas).toHaveAttribute('viewBox','0 0 12 9')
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

  // Exercise native pointer editing after the historical restore.
  const secondResponse = await request.post(`/api/v1/projects/${project.id}/classes`, { headers,
    data: { name: 'Alternate', code: 'ALT', color_hex: '#008844', kind: 'both' } })
  expect(secondResponse.status()).toBe(201)
  const second = await secondResponse.json()
  await page.getByRole('button', { name: 'Отменить / обновить' }).click()
  const alt = page.getByRole('checkbox', { name: 'Alternate', exact: true })
  await expect(alt).toBeEnabled()
  await alt.check()
  await page.getByRole('button', { name: 'Выбор', exact: true }).click()
  const drag = async (x1: number, y1: number, x2: number, y2: number) => {
    const points = await canvas.evaluate((el, v) => {
      const m = (el as unknown as SVGSVGElement).getScreenCTM()!
      return [new DOMPoint(v[0],v[1]), new DOMPoint(v[2],v[3])].map(p => {
        const q = p.matrixTransform(m); return {x:q.x,y:q.y}
      })
    }, [x1,y1,x2,y2])
    await page.mouse.move(points[0].x, points[0].y)
    await page.mouse.down()
    await page.mouse.move(points[1].x, points[1].y, { steps: 5 })
    await page.mouse.up()
  }
  await drag(4,4,5,5)
  await expect(page.getByLabel('x', {exact:true})).toBeVisible()
  const number = async (key: string) => Number(await page.getByLabel(key,{exact:true}).inputValue())
  expect(await number('x')).toBeCloseTo(3, 0)
  expect(await number('y')).toBeCloseTo(3, 0)
  const moved = {x:await number('x'), y:await number('y'), width:await number('width'), height:await number('height')}
  await drag(moved.x+moved.width, moved.y+moved.height,
             moved.x+moved.width+1, moved.y+moved.height+1)
  expect(await number('width')).toBeCloseTo(6,0)
  expect(await number('height')).toBeCloseTo(5,0)
  await page.getByLabel('Класс выбранного объекта').selectOption(second.id)
  const geometry = {x:await number('x'),y:await number('y'),width:await number('width'),height:await number('height')}
  await page.getByRole('checkbox',{name:'Рамки',exact:true}).uncheck()
  await expect(canvas.locator('[data-box]')).toHaveCount(0)
  await page.getByRole('checkbox',{name:'Рамки',exact:true}).check()
  await page.getByRole('checkbox',{name:'Подписи',exact:true}).uncheck()
  await expect(canvas.locator('[data-box] text')).toHaveCount(0)
  await page.getByRole('checkbox',{name:'Подписи',exact:true}).check()
  await expect(canvas.locator('[data-box] text')).toHaveText('Alternate')
  await page.getByRole('button',{name:'+',exact:true}).click()
  await page.getByRole('button',{name:'Рука',exact:true}).click()
  const beforePan = await canvas.getAttribute('viewBox')
  await drag(5,4,6,5)
  expect(await canvas.getAttribute('viewBox')).not.toBe(beforePan)
  await page.getByRole('button',{name:'Fit',exact:true}).click()
  expect({x:await number('x'),y:await number('y'),width:await number('width'),height:await number('height')}).toEqual(geometry)
  await page.getByRole('button',{name:'Сохранить ревизию'}).click()
  await expect(page.getByRole('button',{name:'Ревизия 5 · актуальная'})).toBeVisible()
  const latest = await (await request.get(`/api/v1/annotation-sets/${set.id}`,{headers})).json()
  const fifth = await (await request.get(`/api/v1/annotation-revisions/${latest.latest_revision_id}`,{headers})).json()
  expect(fifth.image_labels.map((l: {class_id:string})=>l.class_id).sort()).toEqual([cls.id,second.id].sort())
  expect(fifth.objects[0]).toEqual({...revision.objects[0],class_id:second.id,geometry})
  // Explicit retry after real commit and lost response; must return the same operation.
  await alt.uncheck()
  await page.route(routePattern,loseResponse)
  await page.getByRole('button',{name:'Сохранить ревизию'}).click()
  await expect(page.getByRole('button',{name:'Повторить ту же операцию'})).toBeEnabled()
  await page.unroute(routePattern,loseResponse)
  const replay = page.waitForResponse(r=>r.url().includes('/revisions') && r.request().method()==='POST')
  await page.getByRole('button',{name:'Повторить ту же операцию'}).click()
  const replayed = await replay
  expect(replayed.status()).toBe(200)
  expect(replayed.request().postDataJSON().operation_id).toBe(operation)
  await expect(page.getByRole('button',{name:'Ревизия 6 · актуальная'})).toBeVisible()
  // Archive a class referenced by the existing object. Refresh must keep history
  // but disable a new incompatible save until the object is removed.
  const archived = await request.delete(`/api/v1/classes/${second.id}`,{headers:{...headers,'If-Match':'"rev-1"'}})
  expect(archived.status()).toBe(204)
  await page.getByRole('button',{name:'Отменить / обновить'}).click()
  await expect(page.getByRole('alert')).toContainText('несовместимые классы')
  await expect(page.getByRole('button',{name:'Сохранить ревизию'})).toBeDisabled()
  await page.getByRole('button',{name:'1. Alternate',exact:true}).click()
  await page.getByRole('button',{name:'Удалить объект'}).click()
  await page.getByRole('button',{name:'Сохранить ревизию'}).click()
  await expect(page.getByRole('button',{name:'Ревизия 7 · актуальная'})).toBeVisible()
  // Different task kinds in the same project/asset, without rewriting prior sets.
  await page.getByLabel('Тип набора').selectOption('classification')
  await page.getByLabel('Имя набора').fill('Classification')
  await page.getByRole('button',{name:'Создать набор'}).click()
  await expect(label).toBeEnabled()
  await expect(page.getByRole('button',{name:'BBox',exact:true})).toBeDisabled()
  await label.check()
  await page.getByRole('button',{name:'Сохранить ревизию'}).click()
  await expect(page.getByRole('button',{name:'Ревизия 1 · актуальная'})).toBeVisible()
  await page.getByLabel('Тип набора').selectOption('detection')
  await page.getByLabel('Имя набора').fill('Detection')
  await page.getByRole('button',{name:'Создать набор'}).click()
  await expect(label).toHaveCount(0)
  await page.getByLabel('Класс нового объекта').selectOption(cls.id)
  await page.getByRole('button',{name:'BBox',exact:true}).click()
  await drag(1,1,4,4)
  await page.getByRole('button',{name:'Сохранить ревизию'}).click()
  await expect(page.getByRole('button',{name:'Ревизия 1 · актуальная'})).toBeVisible()
  const allSets = await (await request.get(`/api/v1/projects/${project.id}/assets/${asset.id}/annotation-sets`,{headers})).json()
  expect(allSets.total).toBe(3)
  for (const row of allSets.items) {
    if (row.task_kind === 'mixed') continue
    const saved = await (await request.get(`/api/v1/annotation-revisions/${row.latest_revision_id}`,{headers})).json()
    expect(saved.image_labels.length).toBe(row.task_kind === 'classification' ? 1 : 0)
    expect(saved.objects.length).toBe(row.task_kind === 'detection' ? 1 : 0)
  }

  const displayRoute = `**/api/v1/assets/${asset.id}/display`
  await page.getByRole('button',{name:'Галерея',exact:true}).click()
  await page.route(displayRoute, route=>route.fulfill({status:200, contentType:'image/png', body:'invalid PNG'}))
  await page.getByRole('button',{name:'Аннотации',exact:true}).click()
  await page.getByLabel('Проект аннотаций').selectOption(project.id)
  await page.getByRole('button',{name:name,exact:false}).click()
  await expect(page.getByRole('status')).toBeVisible()
  await expect(canvas).toHaveCount(0)
  await expect(page.getByRole('button',{name:'Сохранить ревизию'})).toBeDisabled()
  await page.unroute(displayRoute)
  await page.getByLabel('Проект аннотаций').selectOption('')
  await page.getByLabel('Проект аннотаций').selectOption(project.id)
  await page.getByRole('button',{name:name,exact:false}).click()
  await expect(canvas).toBeVisible()
  await page.getByLabel('Набор разметки').selectOption(set.id)
  await expect(page.getByRole('button',{name:'Ревизия 7 · актуальная'})).toBeVisible()
  const changedClass = await request.patch(`/api/v1/classes/${cls.id}`, {
    headers: {...headers,'If-Match':'"rev-1"'}, data:{name:'Renamed defect',color_hex:'#2244FF'}
  })
  expect(changedClass.status()).toBe(200)
  await page.getByRole('button',{name:'Отменить / обновить'}).click()
  await expect(page.getByRole('checkbox',{name:'Renamed defect',exact:true})).toBeEnabled()
  await page.getByRole('button',{name:'Ревизия 1',exact:true}).click()
  await expect(canvas.locator('[data-box] text')).toHaveText('Defect')
  await expect(canvas.locator('[data-box] rect').first()).toHaveAttribute('stroke',/#ff0000/i)
  const originalRect = await canvas.locator('[data-box] rect').first().evaluate(el=>['x','y','width','height'].map(k=>el.getAttribute(k)))
  const viewport = page.viewportSize()
  await page.setViewportSize({width:1500,height:950})
  await expect(canvas).toBeVisible()
  expect(await canvas.locator('[data-box] rect').first().evaluate(el=>['x','y','width','height'].map(k=>el.getAttribute(k)))).toEqual(originalRect)
  if (viewport) await page.setViewportSize(viewport)
  await expect(page.getByRole('button',{name:'Сохранить ревизию'})).toBeDisabled()

  // Detach the annotated image via actual Gallery controls, then reattach globally.
  await page.getByRole('button',{name:'Галерея',exact:true}).click()
  await page.getByLabel('Проект галереи').selectOption('')
  await page.getByRole('button',{name:'Просмотреть '+name}).click()
  const viewer = page.getByRole('dialog',{name:'Просмотр '+name})
  const detach = viewer.getByRole('button',{name:'Отвязать от '+project.name})
  await expect(detach).toBeEnabled()
  page.once('dialog',d=>d.accept())
  await detach.click()
  await expect(detach).toHaveCount(0)
  const detached = await (await request.get(`/api/v1/annotation-sets/${set.id}`,{headers})).json()
  expect(detached.is_editable).toBe(false)
  expect(detached.latest_revision_no).toBe(7)
  const blocked = await request.post(`/api/v1/annotation-sets/${set.id}/revisions`,{headers,data:{
    base_revision_id:detached.latest_revision_id,operation_id:randomUUID(),image_labels:[],objects:[]
  }})
  expect(blocked.status()).toBe(409)
  await viewer.getByLabel('Добавить в проект').selectOption(project.id)
  await viewer.getByRole('button',{name:'Привязать изображение'}).click()
  await expect(detach).toBeVisible()
  await viewer.getByRole('button',{name:'Закрыть просмотр'}).click()
  await page.getByLabel('Проект галереи').selectOption(project.id)
  await page.getByRole('button',{name:'Просмотреть '+name}).click()
  await page.getByRole('button',{name:'Разметить',exact:true}).click()
  await page.getByLabel('Набор разметки').selectOption(set.id)
  await expect(page.getByRole('button',{name:'Ревизия 7 · актуальная'})).toBeVisible()
  await expect(page.getByRole('checkbox',{name:'Renamed defect',exact:true})).toBeEnabled()
  expect(await (await request.get(`/api/v1/annotation-revisions/${revision.id}`,{headers})).json()).toEqual(revision)
})
