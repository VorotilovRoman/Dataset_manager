import { apiRequest } from './client'
import type { CatalogPage } from '../types/catalog'
import type { Dataset, Version, Item, ItemsPage, SplitSpec, Validation, Stats, PublishCommand } from '../types/datasets'

export class DatasetReadConflict extends Error {}

const ds = (id: string) => '/datasets/' + encodeURIComponent(id)
const ver = (id: string) => '/dataset-versions/' + encodeURIComponent(id)
const json = (method: string, body: object): RequestInit => ({
  method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
})
async function revisioned<T extends { revision: number }>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  let tag: string | null = null
  const value = await apiRequest<T>(path, token, init, response => { tag = response.headers.get('ETag') })
  if (tag !== '"rev-' + value.revision + '"') throw new DatasetReadConflict('ETag не соответствует revision; обновите данные')
  return value
}
async function all<T extends { id: string }>(load: (offset: number) => Promise<CatalogPage<T>>): Promise<T[]> {
  const rows: T[] = []
  const ids = new Set<string>()
  let total: number | undefined
  for (;;) {
    const page = await load(rows.length)
    if (page.offset !== rows.length || (total !== undefined && total !== page.total)) throw new DatasetReadConflict('Список изменился; обновите данные')
    total = page.total
    for (const item of page.items) {
      if (ids.has(item.id)) throw new DatasetReadConflict('Список изменился; обновите данные')
      ids.add(item.id); rows.push(item)
    }
    if (rows.length === page.total) return rows
    if (rows.length > page.total) throw new DatasetReadConflict('Некорректное число записей')
    if (!page.items.length) throw new DatasetReadConflict('Неполная страница')
  }
}
export const listDatasets = (t: string, p: string, archived: boolean, signal?: AbortSignal) =>
  all(offset => apiRequest<CatalogPage<Dataset>>('/projects/' + encodeURIComponent(p) + '/datasets?limit=100&offset=' + offset + '&include_archived=' + archived, t, { signal }))
export const listVersions = (t: string, id: string, signal?: AbortSignal) =>
  all(offset => apiRequest<CatalogPage<Version>>(ds(id) + '/versions?limit=100&offset=' + offset, t, { signal }))
export const getDataset = (t: string, id: string, signal?: AbortSignal) => revisioned<Dataset>(ds(id), t, { signal })
export const getVersion = (t: string, id: string, signal?: AbortSignal) => revisioned<Version>(ver(id), t, { signal })
export const createDataset = (t: string, p: string, name: string, description: string | null) =>
  revisioned<Dataset>('/projects/' + encodeURIComponent(p) + '/datasets', t, json('POST', { name, description }))
export const editDataset = (t: string, d: Dataset, name: string, description: string | null) =>
  revisioned<Dataset>(ds(d.id), t, json('PATCH', { expected_revision: d.revision, name, description }))
export const archiveDataset = (t: string, d: Dataset) =>
  apiRequest<void>(ds(d.id) + '?expected_revision=' + d.revision, t, { method: 'DELETE' })
export const createDraft = (t: string, d: Dataset) =>
  revisioned<Version>(ds(d.id) + '/versions', t, json('POST', { expected_revision: d.revision }))
export async function readItems(t: string, v: Version, signal?: AbortSignal): Promise<Item[]> {
  const rows: Item[] = []
  const ids = new Set<string>()
  let total: number | undefined
  for (;;) {
    const page = await revisioned<ItemsPage>(ver(v.id) + '/items?limit=100&offset=' + rows.length, t, { signal })
    if (page.revision !== v.revision || page.offset !== rows.length || (total !== undefined && page.total !== total))
      throw new DatasetReadConflict('Версия изменилась при чтении страниц; обновите данные')
    total = page.total
    for (const item of page.items) {
      if (ids.has(item.asset_id)) throw new DatasetReadConflict('Повтор изображения в страницах')
      ids.add(item.asset_id); rows.push(item)
    }
    if (rows.length === total) return rows
    if (!page.items.length || rows.length > total) throw new DatasetReadConflict('Неполная страница состава')
  }
}
export const saveItems = (t: string, v: Version, items: Item[]) =>
  revisioned<Version>(ver(v.id) + '/items', t, json('PUT', { expected_revision: v.revision, items }))
export const autoSplit = (t: string, v: Version, spec: SplitSpec) =>
  revisioned<Version>(ver(v.id) + '/split', t, json('POST', { expected_revision: v.revision, ...spec }))
export const validate = (t: string, v: Version, allow_unannotated: boolean, signal?: AbortSignal) =>
  revisioned<Validation>(ver(v.id) + '/validate', t, { ...json('POST', { expected_revision: v.revision, allow_unannotated }), signal })
export const publish = (t: string, id: string, command: PublishCommand) =>
  revisioned<Version>(ver(id) + '/publish', t, json('POST', command))
export const stats = (t: string, id: string, signal?: AbortSignal) =>
  revisioned<Stats>(ver(id) + '/stats', t, { signal })
