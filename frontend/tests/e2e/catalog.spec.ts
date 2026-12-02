import { test, expect } from '@playwright/test'

const token = process.env.IDM_E2E_TOKEN

// Real CRUD tests deliberately mutate the catalog: run only on disposable Compose volumes.
test.beforeEach(() => {
  test.skip(process.env.IDM_E2E_CATALOG !== '1', 'Catalog E2E requires isolated disposable Compose storage')
})

test('React catalog CRUD via live REST, with stale revision protection', async ({ page, request }) => {
  test.setTimeout(90_000)
  if (!token) throw new Error('IDM_E2E_TOKEN must be set')
  const suffix = Math.random().toString(36).slice(2, 10)
  const domainSlug = `ui-domain-${suffix}`
  const projectSlug = `ui-project-${suffix}`
  const domainName = `Область UI ${suffix}`
  const projectName = `Проект UI ${suffix}`
  const base = process.env.IDM_E2E_BASE_URL || 'http://127.0.0.1:5173'
  const headers = { Authorization: `Bearer ${token}` }
  await page.goto('/')
  await page.getByLabel('API Token').fill(token)
  await page.getByRole('button', { name: 'Подключиться' }).last().click()
  await page.getByRole('button', { name: 'Каталог' }).click()
  await expect(page.getByRole('heading', { name: 'Управление каталогом' })).toBeVisible()

  // Domain is created with the actual React modal, never through the test API client.
  await page.getByRole('tab', { name: 'Предметные области' }).click()
  await page.getByRole('button', { name: 'Создать' }).click()
  let dialog = page.getByRole('dialog', { name: 'Новая запись' })
  await dialog.getByLabel('Название').fill(domainName)
  await dialog.getByLabel('Slug').fill(domainSlug)
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Запись создана' })).toBeVisible()
  await expect(page.getByRole('cell', { name: domainSlug })).toBeVisible()

  // Create project with the new domain assigned.
  await page.getByRole('tab', { name: 'Проекты' }).click()
  await page.getByRole('button', { name: 'Создать' }).click()
  dialog = page.getByRole('dialog', { name: 'Новая запись' })
  await dialog.getByLabel('Название').fill(projectName)
  await dialog.getByLabel('Slug').fill(projectSlug)
  await dialog.getByLabel('Предметная область').selectOption({ label: domainName })
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page.getByRole('cell', { name: projectSlug })).toBeVisible()

  // An external client commits a newer revision while the edit form is open.
  const projects = await request.get(`${base}/api/v1/projects?q=${projectSlug}`, { headers })
  expect(projects.ok()).toBeTruthy()
  const project = (await projects.json()).items.find((item: { slug: string }) => item.slug === projectSlug)
  expect(project).toBeTruthy()
  await page.getByRole('button', { name: `Изменить ${projectName}` }).click()
  dialog = page.getByRole('dialog', { name: 'Редактирование записи' })
  await dialog.getByLabel('Название').fill(`Новая редакция ${suffix}`)
  const changed = await request.patch(`${base}/api/v1/projects/${project.id}`, {
    headers: { ...headers, 'If-Match': `"rev-${project.revision}"` },
    data: { description: 'Изменено вторым клиентом' },
  })
  expect(changed.status()).toBe(200)
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(dialog.getByRole('alert')).toContainText('Конфликт версий (412)')
  await expect(dialog.getByRole('button', { name: 'Сохранить' })).toBeDisabled()
  await dialog.getByRole('button', { name: 'Отмена' }).click()
  // Hold the actual GET responses until we have proved stale rows cannot
  // be reopened. No fixed sleep and no fake catalog data.
  let releaseRefresh!: () => void
  let enteredRefresh!: () => void
  const refreshGate = new Promise<void>(resolve => { releaseRefresh = resolve })
  const entered = new Promise<void>(resolve => { enteredRefresh = resolve })
  const matchesPage = (url: URL) => url.pathname === '/api/v1/projects' &&
    url.searchParams.get('limit') === '20'
  // Only intercept the table request, once. Playwright removes this handler
  // after its first match; never unroute a handler while it is still running.
  await page.route(matchesPage, async route => {
    enteredRefresh()
    await refreshGate
    await route.continue()
  }, { times: 1 })
  const refreshed = page.waitForResponse(res =>
    matchesPage(new URL(res.url())) && res.request().method() === 'GET')
  try {
    await page.getByRole('button', { name: 'Обновить каталог' }).click()
    await entered
    await expect(page.getByRole('button', { name: `Изменить ${projectName}` })).toHaveCount(0)
  } finally {
    releaseRefresh()
  }
  const refreshResponse = await refreshed
  expect(refreshResponse.status()).toBe(200)
  const currentProject = (await refreshResponse.json()).items.find(
    (item: { id: string }) => item.id === project.id)
  expect(currentProject?.revision).toBe((await changed.json()).revision)
  await page.getByRole('button', { name: `Изменить ${projectName}` }).click()
  dialog = page.getByRole('dialog', { name: 'Редактирование записи' })
  await dialog.getByLabel('Название').fill(`Обновлённый проект ${suffix}`)
  const saved = page.waitForResponse(res =>
    new URL(res.url()).pathname === `/api/v1/projects/${project.id}` &&
    res.request().method() === 'PATCH')
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  const savedResponse = await saved
  expect(savedResponse.status()).toBe(200)
  expect((await savedResponse.json()).name).toBe(`Обновлённый проект ${suffix}`)
  await expect(page.getByRole('button', { name: `Открыть классы Обновлённый проект ${suffix}` })).toBeVisible()

  // Class create, edit, archive; an archived record appears via explicit toggle.
  await page.getByRole('button', { name: `Открыть классы Обновлённый проект ${suffix}` }).click()
  await page.getByRole('button', { name: 'Создать' }).click()
  dialog = page.getByRole('dialog', { name: 'Новая запись' })
  await dialog.getByLabel('Название').fill('Дефект пайки')
  await dialog.getByLabel('Код').fill('SOLDER_DEFECT')
  await dialog.getByLabel('Тип класса').selectOption('object')
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page.getByRole('cell', { name: 'SOLDER_DEFECT' })).toBeVisible()
  await page.getByRole('button', { name: 'Изменить Дефект пайки' }).click()
  dialog = page.getByRole('dialog', { name: 'Редактирование записи' })
  await dialog.getByLabel('Название').fill('Дефект контакта')
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page.getByRole('button', { name: 'Архивировать Дефект контакта' })).toBeVisible()
  await page.getByRole('button', { name: 'Архивировать Дефект контакта' }).click()
  dialog = page.getByRole('dialog', { name: 'Подтверждение удаления' })
  await dialog.getByRole('button', { name: 'Подтвердить' }).click()
  await page.getByLabel('Показывать архивные').check()
  await expect(page.getByRole('cell', { name: 'Архив', exact: true })).toBeVisible()

  // Verify the filter is a server-backed query, then soft-delete the project.
  await page.getByRole('tab', { name: 'Проекты' }).click()
  await page.getByRole('textbox', { name: 'Поиск в каталоге' }).fill(projectSlug)
  const searched = page.waitForResponse(res => res.url().includes('/api/v1/projects?') &&
    res.url().includes('q=') && res.request().method() === 'GET')
  await page.getByRole('button', { name: 'Найти' }).click()
  expect((await searched).status()).toBe(200)
  await expect(page.getByRole('button', { name: `Удалить Обновлённый проект ${suffix}` })).toBeVisible()
  await page.getByRole('button', { name: `Удалить Обновлённый проект ${suffix}` }).click()
  dialog = page.getByRole('dialog', { name: 'Подтверждение удаления' })
  await dialog.getByRole('button', { name: 'Подтвердить' }).click()
  await expect(page.getByText('Записи не найдены. Создайте первую или измените фильтры.')).toBeVisible()

  // A soft-deleted project still references its Domain: both providers must reject deletion.
  await page.getByRole('tab', { name: 'Предметные области' }).click()
  await page.getByRole('button', { name: `Удалить ${domainName}` }).click()
  dialog = page.getByRole('dialog', { name: 'Подтверждение удаления' })
  await dialog.getByRole('button', { name: 'Подтвердить' }).click()
  await expect(dialog.getByRole('alert')).toContainText('Конфликт (409)')
  await dialog.getByRole('button', { name: 'Отмена' }).click()

  // A free Domain is actually deletable using the same user-facing dialog.
  await page.getByRole('button', { name: 'Создать' }).click()
  dialog = page.getByRole('dialog', { name: 'Новая запись' })
  await dialog.getByLabel('Название').fill('Независимая область')
  await dialog.getByLabel('Slug').fill(`ui-free-${suffix}`)
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await page.getByRole('button', { name: 'Удалить Независимая область' }).click()
  dialog = page.getByRole('dialog', { name: 'Подтверждение удаления' })
  await dialog.getByRole('button', { name: 'Подтвердить' }).click()
  await expect(page.getByRole('button', { name: 'Удалить Независимая область' })).toHaveCount(0)
})


test('React project list uses real server pagination and search', async ({ page, request }) => {
  test.setTimeout(120_000)
  if (!token) throw new Error('IDM_E2E_TOKEN must be set')
  const suffix = Math.random().toString(36).slice(2, 10)
  const base = process.env.IDM_E2E_BASE_URL || 'http://127.0.0.1:5173'
  const headers = { Authorization: `Bearer ${token}` }
  const created: { id: string; revision: number }[] = []
  for (let n = 0; n < 21; n++) {
    const response = await request.post(`${base}/api/v1/projects`, {
      headers, data: {
        name: `Paged ${suffix} ${String(n).padStart(2, '0')}`,
        slug: `paged-${suffix}-${String(n).padStart(2, '0')}`,
        description: null, domain_id: null,
      },
    })
    expect(response.status()).toBe(201)
    created.push(await response.json() as { id: string; revision: number })
  }
  await page.goto('/')
  await page.getByLabel('API Token').fill(token)
  await page.getByRole('button', { name: 'Подключиться' }).last().click()
  await page.getByRole('button', { name: 'Каталог' }).click()
  await expect(page.getByRole('tab', { name: 'Проекты' })).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByRole('button', { name: 'Далее' })).toBeEnabled()
  await page.getByRole('button', { name: 'Далее' }).click()
  await expect(page.getByText('2 / 2', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Назад' })).toBeEnabled()
  await page.getByRole('button', { name: 'Назад' }).click()
  await expect(page.getByText('1 / 2', { exact: true })).toBeVisible()

  const search = page.getByRole('textbox', { name: 'Поиск в каталоге' })
  await search.fill(`Paged ${suffix} 20`)
  await page.getByRole('button', { name: 'Найти' }).click()
  await expect(page.getByRole('cell', { name: `Paged ${suffix} 20`, exact: true })).toBeVisible()
  await expect(page.locator('.catalog-pagination > span')).toHaveText('Всего: 1')

  // Preserve the existing matrix's clean-catalog assumption: soft-delete every
  // pagination fixture before verify_catalog_live runs after Playwright.
  for (const item of created) {
    const response = await request.delete(`${base}/api/v1/projects/${item.id}`, {
      headers: { ...headers, 'If-Match': `"rev-${item.revision}"` },
    })
    expect(response.status()).toBe(204)
  }
})
