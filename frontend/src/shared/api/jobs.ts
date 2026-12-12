import { apiRequest, ApiError } from './client'
import type { CatalogPage } from '../types/catalog'

export type JobState = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
export interface Job {
  id: string; kind: 'yolo_detect_export' | 'integrity_check'; state: JobState
  revision: number; attempt: number; done: number; total: number | null; progress: number
  cancel_requested: boolean; retryable: boolean; error_code: string | null
  created_at: string; updated_at: string; artifact: { byte_size: number; sha256: string } | null
}
export interface ExportCommand {
  expected_revision: number; allow_draft: boolean; allow_unannotated: boolean; unsupported_format?: 'skip' | 'png' | 'jpeg'
}
export type Admission = { key: string; versionId: string; command: ExportCommand } | { key: string }
export interface Issue { code: string; severity: string; entity_type: string; entity_id: string | null }
export interface IssuePage extends CatalogPage<Issue> { status: 'pass' | 'fail' | 'inconclusive' }
export interface ExportSummary extends CatalogPage<{index: number; id: string; code: string; name: string; kind: string; class_revision: number}> {
  version_id: string; revision: number; snapshot_sha256: string
  exported_counts: Record<string, number>; skipped_counts: Record<string, number>; warning_counts: Record<string, number>
}
const path = (id: string) => '/jobs/' + encodeURIComponent(id)
const json = (body: object): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
async function tagged(t: string, p: string, init: RequestInit): Promise<Job> {
  let etag: string | null = null
  const result = await apiRequest<Job>(p, t, init, r => { etag = r.headers.get('ETag') })
  if (!Number.isSafeInteger(result.revision) || result.revision < 1 || etag !== '"rev-' + result.revision + '"')
    throw new Error('ETag задания не соответствует ревизии')
  return result
}
export const listJobs = (t: string, offset = 0, state = '', signal?: AbortSignal) =>
  apiRequest<CatalogPage<Job>>('/jobs?limit=20&offset=' + offset + (state ? '&state=' + encodeURIComponent(state) : ''), t, { signal })
export const getJob = (t: string, id: string, signal?: AbortSignal) => tagged(t, path(id), { signal })
export const admit = (t: string, pending: Admission, signal?: AbortSignal) => {
  const init: RequestInit = 'versionId' in pending ? json(pending.command) : { method: 'POST' }
  return tagged(t, 'versionId' in pending ? '/dataset-versions/' + encodeURIComponent(pending.versionId) + '/exports' : '/admin/integrity-check',
    { ...init, signal, headers: { ...init.headers, 'Idempotency-Key': pending.key } })
}
export const mutateJob = (t: string, job: Job, action: 'cancel' | 'retry', signal?: AbortSignal) =>
  tagged(t, path(job.id) + '/' + action, { ...json({ expected_revision: job.revision }), signal })
export const issues = (t: string, id: string, offset = 0, signal?: AbortSignal) =>
  apiRequest<IssuePage>(path(id) + '/issues?limit=20&offset=' + offset, t, { signal })
export const summary = (t: string, id: string, offset = 0, signal?: AbortSignal) =>
  apiRequest<ExportSummary>(path(id) + '/export-summary?limit=20&offset=' + offset, t, { signal })

// WebCrypto is not a streaming hash. Limit browser memory; native Qt
// streams larger results. Verify before handing bytes to the browser.
export const BROWSER_LIMIT = 256 * 1024 * 1024
export async function download(t: string, job: Job, signal: AbortSignal): Promise<Blob> {
  const a = job.artifact
  if (job.state !== 'completed' || !a || !Number.isSafeInteger(a.byte_size) ||
      a.byte_size <= 0 || a.byte_size > BROWSER_LIMIT || !/^[a-f0-9]{64}$/.test(a.sha256))
    throw new Error('Артефакт недоступен или превышает лимит браузера 256 МиБ; используйте PySide6')
  if (!globalThis.crypto?.subtle) throw new Error('Для проверки SHA-256 нужен HTTPS или localhost')
  const r = await fetch('/api/v1' + path(job.id) + '/download', {
    headers: { Authorization: 'Bearer ' + t }, signal, redirect: 'error',
  })
  if (!r.ok) throw new ApiError(r.status, '', 'Скачивание: HTTP ' + r.status)
  if (r.headers.get('X-Content-SHA256') !== a.sha256 || r.headers.get('Content-Length') !== String(a.byte_size))
    throw new Error('Заголовки артефакта не совпадают с заданием')
  if (!r.body) throw new Error('Пустой ответ')
  const reader = r.body.getReader()
  const bytes = new Uint8Array(a.byte_size)
  let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      if (size + value.byteLength > bytes.byteLength) throw new Error('Превышен размер артефакта')
      bytes.set(value, size); size += value.byteLength
    }
  } finally { await reader.cancel().catch(() => {}); reader.releaseLock() }
  if (signal.aborted) throw new DOMException('Отменено', 'AbortError')
  if (size !== a.byte_size) throw new Error('Размер артефакта не совпадает')
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  const hash = Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, '0')).join('')
  if (signal.aborted) throw new DOMException('Отменено', 'AbortError')
  if (hash !== a.sha256) throw new Error('SHA-256 артефакта не совпадает')
  return new Blob([bytes], {type: job.kind === 'integrity_check' ? 'application/json' : 'application/zip'})
}
