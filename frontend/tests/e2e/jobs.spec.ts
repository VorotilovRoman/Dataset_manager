import { test, expect } from '@playwright/test'
import { randomUUID, createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'

const token = process.env.IDM_E2E_TOKEN
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAwAAAAJCAIAAACJ2loDAAAAGElEQVR4nGOUC8hjIASYCKoYVcTAwMAAACk1AO52Sa8BAAAAAElFTkSuQmCC','base64')

test('Stage 6 embedded jobs workspace', async ({page,request}) => {
  test.skip(process.env.IDM_E2E_STAGE3_ISOLATED!=='1','Disposable provider only')
  if (!token) throw new Error('Missing isolated token')
  test.setTimeout(200000)
  page.setDefaultTimeout(15000)
  const headers={Authorization:'Bearer '+token}
  async function post(path:string,data:object,status=201) {
    const r=await request.post('/api/v1'+path,{headers,data})
    expect(r.status()).toBe(status)
    return r.json()
  }
  const p=await post('/projects',{name:'GUI jobs '+randomUUID(),slug:'gui-'+randomUUID()})
  const c=await post('/projects/'+p.id+'/classes',{name:'Pinned class',code:'PINNED',kind:'object',color_hex:'#123456'})
  const upload=await request.post('/api/v1/projects/'+p.id+'/assets',{headers,multipart:{file:{name:'fixture.png',mimeType:'image/png',buffer:png}}})
  expect(upload.status()).toBe(201)
  const asset=(await upload.json()).asset
  const scope=await post('/annotation-sets',{project_id:p.id,asset_id:asset.id,name:'Historical',task_kind:'detection'})
  const pin=await post('/annotation-sets/'+scope.id+'/revisions',{base_revision_id:null,operation_id:randomUUID(),image_labels:[],objects:[{id:randomUUID(),class_id:c.id,kind:'bbox',geometry:{x:1,y:1,width:2,height:2}}]})
  const dataset=await post('/projects/'+p.id+'/datasets',{name:'GUI corpus'})
  const first=await post('/datasets/'+dataset.id+'/versions',{expected_revision:dataset.revision})
  const items=[{asset_id:asset.id,annotation_revision_id:pin.id,split:'train'}]
  async function fill(v:any) {
    const r=await request.put('/api/v1/dataset-versions/'+v.id+'/items',{headers,data:{expected_revision:v.revision,items}})
    expect(r.status()).toBe(200);return r.json()
  }
  const filled=await fill(first)
  const published=await post('/dataset-versions/'+first.id+'/publish',{expected_revision:filled.revision,operation_id:randomUUID(),allow_unannotated:false},200)
  const freshDataset=await (await request.get('/api/v1/datasets/'+dataset.id,{headers})).json()
  const draft=await fill(await post('/datasets/'+dataset.id+'/versions',{expected_revision:freshDataset.revision}))
  await post('/annotation-sets/'+scope.id+'/revisions',{base_revision_id:pin.id,operation_id:randomUUID(),image_labels:[],objects:[]})
  const denied=await request.get('/api/v1/jobs');expect(denied.status()).toBe(401)
  async function connect() {
    await page.goto('/')
    await page.getByLabel('API Token').fill(token!)
    await page.getByRole('button',{name:'Подключиться'}).last().click()
    await page.getByRole('button',{name:'Экспорт и задания',exact:true}).click()
  }
  await connect()
  await page.getByLabel('Проект экспорта').selectOption(p.id)
  await page.getByLabel('Датасет экспорта').selectOption(dataset.id)
  await expect(page.getByLabel('Версия экспорта')).toHaveValue(published.id)
  const selected=page.getByTestId('selected-job')
  const create=page.getByRole('button',{name:'Создать экспорт',exact:true})
  const exportRoute='**/api/v1/dataset-versions/'+published.id+'/exports'
  const format = page.getByLabel('Несовместимые изображения')
  await expect(format).toHaveValue('skip')
  await format.selectOption('png')
  let key='',accepted=''
  // Actual server accepts the POST, then the browser loses its response.
  await page.route(exportRoute,async route=>{
    expect(route.request().postDataJSON().unsupported_format).toBe('png')
    key=route.request().headers()['idempotency-key']
    const r=await route.fetch();expect(r.status()).toBe(202);accepted=(await r.json()).id
    await route.abort('failed')
  },{times:1})
  await create.click()
  await expect(page.getByRole('button',{name:'Повторить тот же запрос'})).toBeEnabled()
  await page.route(exportRoute,async route=>{
    expect(route.request().headers()['idempotency-key']).toBe(key)
    expect(route.request().postDataJSON().unsupported_format).toBe('png')
    await route.continue()
  },{times:1})
  await page.getByRole('button',{name:'Повторить тот же запрос'}).click()
  await expect(selected).toHaveAttribute('data-job-id',accepted)
  await expect(selected).toHaveAttribute('data-state','completed',{timeout:40000})
  expect((await (await request.get('/api/v1/jobs',{headers})).json()).total).toBe(1)
  await page.getByRole('button',{name:'Сводка экспорта'}).click()
  await expect(page.getByRole('heading',{name:'Сводка YOLO Detect'})).toBeVisible()
  await expect(selected.getByText('Pinned class · PINNED')).toBeVisible()
  const metadata=await (await request.get('/api/v1/jobs/'+accepted,{headers})).json()
  const binaryRoute='**/api/v1/jobs/'+accepted+'/download'
  let downloads=0
  page.on('download',()=>downloads++)
  await page.route(binaryRoute,async route=>{
    const response=await route.fetch();const body=await response.body()
    body[0]^=1
    await route.fulfill({response,body})
  },{times:1})
  await page.getByRole('button',{name:'Скачать результат'}).click()
  await expect(page.getByRole('alert')).toContainText('SHA-256')
  expect(downloads).toBe(0)
  const event=page.waitForEvent('download')
  await page.getByRole('button',{name:'Скачать результат'}).click()
  const d=await event
  const path=await d.path();if (!path)throw new Error('Missing downloaded file')
  const bytes=await readFile(path)
  expect(bytes.length).toBe(metadata.artifact.byte_size)
  expect(createHash('sha256').update(bytes).digest('hex')).toBe(metadata.artifact.sha256)
  expect(bytes.subarray(0,2).toString()).toBe('PK')
  // Controlled disposable handler pauses only explicit draft exports.
  await page.getByLabel('Версия экспорта').selectOption(draft.id)
  await expect(create).toBeDisabled()
  await page.getByLabel('Разрешить экспорт черновика (точная ревизия, без публикации)').check()
  await create.click()
  await expect(selected).not.toHaveAttribute('data-job-id',accepted)
  const cancelId=await selected.getAttribute('data-job-id')
  await expect(selected).toHaveAttribute('data-state','running',{timeout:20000})
  await page.getByRole('button',{name:'Отменить задание'}).click()
  await expect(selected).toHaveAttribute('data-state','cancelled',{timeout:20000})
  await page.getByLabel('Разрешить изображения без закреплённой разметки (пропускаются)').check()
  await create.click()
  await expect(selected).not.toHaveAttribute('data-job-id',cancelId!)
  await expect(selected).toHaveAttribute('data-state','failed',{timeout:20000})
  await page.getByRole('button',{name:'Повторить задание'}).click()
  await expect(selected).toHaveAttribute('data-state','completed',{timeout:40000})
  const retried=await (await request.get('/api/v1/jobs/'+await selected.getAttribute('data-job-id'),{headers})).json()
  expect(retried.attempt).toBe(2)
  await page.getByRole('button',{name:'Запустить глубокую диагностику'}).click()
  await expect(selected).not.toHaveAttribute('data-job-id',retried.id)
  await expect(selected).toHaveAttribute('data-state','completed',{timeout:40000})
  await page.getByRole('button',{name:'Показать нарушения'}).click()
  await expect(selected.getByRole('heading',{name:'Целостность: PASS'})).toBeVisible()
  const integrityId=await selected.getAttribute('data-job-id')
  await connect()
  await page.getByRole('button',{name:'Открыть '+integrityId}).click()
  await expect(selected).toHaveAttribute('data-state','completed')
  await page.getByRole('button',{name:'Показать нарушения'}).click()
  await expect(selected.getByRole('heading',{name:'Целостность: PASS'})).toBeVisible()
  expect((await (await request.get('/api/v1/jobs',{headers})).json()).total).toBe(4)
  console.log('STAGE6 REACT JOBS FLOW PASS - verified ZIP, same-key replay, actual cancel/retry, integrity and reopen')
})
