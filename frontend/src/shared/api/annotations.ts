import { apiRequest } from './client'
import type { CatalogPage } from '../types/catalog'
import type { AnnotationSet, Revision, RevisionSummary, SaveRevision, TaskKind } from '../types/annotations'

const json = (payload: object): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
async function all<T>(load: (offset: number) => Promise<CatalogPage<T>>, signal?: AbortSignal): Promise<T[]> {
  const rows: T[] = []
  for (;;) {
    signal?.throwIfAborted()
    const page = await load(rows.length)
    rows.push(...page.items)
    if (rows.length >= page.total) return rows
    if (!page.items.length) throw new Error('Получена неполная страница')
  }
}
export const listSets = (token: string, pid: string, aid: string, signal?: AbortSignal) =>
  all(offset => apiRequest<CatalogPage<AnnotationSet>>(`/projects/${pid}/assets/${aid}/annotation-sets?limit=100&offset=${offset}`, token, { signal }), signal)
export const getSet = (token: string, sid: string, signal?: AbortSignal) =>
  apiRequest<AnnotationSet>(`/annotation-sets/${sid}`, token, { signal })
export const createSet = (token: string, pid: string, aid: string, name: string, task_kind: TaskKind) =>
  apiRequest<AnnotationSet>('/annotation-sets', token, json({ project_id: pid, asset_id: aid, name, task_kind }))
export const listRevisions = (token: string, sid: string, signal?: AbortSignal) =>
  all(offset => apiRequest<CatalogPage<RevisionSummary>>(`/annotation-sets/${sid}/revisions?limit=100&offset=${offset}`, token, { signal }), signal)
export const getRevision = (token: string, rid: string, signal?: AbortSignal) =>
  apiRequest<Revision>(`/annotation-revisions/${rid}`, token, { signal })
export const saveRevision = (token: string, sid: string, payload: SaveRevision) =>
  apiRequest<Revision>(`/annotation-sets/${sid}/revisions`, token, json(payload))
