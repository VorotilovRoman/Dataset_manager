import { ApiError, apiRequest } from './client'
import type { Asset, AssetPage, AssetQuery, AssetUploadResponse, BatchUploadResponse, AssetMembership, AssetIntegrity, AssetUserMetadata } from '../types/assets'

function queryString(query: AssetQuery): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  return params.size ? '?' + params.toString() : ''
}

/** Always send the bearer token in a header; never in an image URL. */
export function listAssets(token: string, query: AssetQuery, signal?: AbortSignal): Promise<AssetPage> {
  const { project_id: projectId, ...filters } = query
  const path = projectId ? `/projects/${projectId}/assets` : '/assets'
  return apiRequest<AssetPage>(path + queryString(filters), token, { signal })
}

export function uploadAssets(
  token: string, projectId: string, files: File[], signal?: AbortSignal,
): Promise<BatchUploadResponse | AssetUploadResponse> {
  const data = new FormData()
  if (files.length === 1) {
    data.append('file', files[0], files[0].name)
    return apiRequest<AssetUploadResponse>(`/projects/${projectId}/assets`, token, {
      method: 'POST', body: data, signal,
    })
  }
  for (const file of files) data.append('files', file, file.name)
  return apiRequest<BatchUploadResponse>(`/projects/${projectId}/assets/batch`, token, {
    method: 'POST', body: data, signal,
  })
}

export async function assetBinary(
  token: string,
  assetId: string,
  kind: 'file' | 'thumbnail' | 'display',
  signal?: AbortSignal,
): Promise<Blob> {
  const response = await fetch(`/api/v1/assets/${encodeURIComponent(assetId)}/${kind}`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  })
  if (!response.ok) {
    let code = ''
    let message = `HTTP ${response.status}`
    let requestId: string | undefined
    try {
      const payload = await response.json() as {
        error?: { code?: string; message?: string }; request_id?: string
      }
      code = payload.error?.code || ''
      message = payload.error?.message || message
      requestId = payload.request_id
    } catch { /* Unexpected non-JSON error response */ }
    throw new ApiError(response.status, code, message, requestId)
  }
  return response.blob()
}


/** Verify the complete original before exposing it as a browser download.

 * A successful HTTP 200 (or even X-Content-SHA256) is not evidence that
 * received bytes match the immutable catalog. WebCrypto hashes the Blob
 * in browser memory: this does not claim streaming/low-memory SHA.
 * Cancellation is rechecked after the asynchronous digest so no stale
 * download can be published.
 */
export async function verifiedAssetOriginal(
  token: string,
  asset: Pick<Asset, 'id' | 'byte_size' | 'sha256'>,
  signal?: AbortSignal,
): Promise<Blob> {
  const aborted = () => {
    if (signal?.aborted) throw new DOMException('Передача отменена', 'AbortError')
  }
  aborted()
  const blob = await assetBinary(token, asset.id, 'file', signal)
  aborted()
  if (!Number.isSafeInteger(asset.byte_size) || asset.byte_size <= 0 ||
      blob.size !== asset.byte_size) {
    throw new Error('Размер оригинала не совпадает с каталогом')
  }
  if (!/^[a-f0-9]{64}$/.test(asset.sha256)) {
    throw new Error('Некорректная контрольная сумма оригинала в каталоге')
  }
  const digest = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer())
  aborted()
  const sha = Array.from(new Uint8Array(digest), byte =>
    byte.toString(16).padStart(2, '0')).join('')
  if (sha !== asset.sha256) {
    throw new Error('SHA-256 оригинала не совпадает с каталогом')
  }
  return blob
}

export async function listMemberships(token: string, assetId: string, signal?: AbortSignal) {
  const items: AssetMembership[] = []
  for (;;) {
    const page = await apiRequest<{ items: AssetMembership[], total?: number }>(
      `/assets/${assetId}/memberships?limit=100&offset=${items.length}`, token, { signal })
    items.push(...page.items)
    if (!page.items.length || page.total === undefined || items.length >= page.total) return { items }
  }
}

export const attachAsset = (token: string, projectId: string, assetId: string) =>
  apiRequest<AssetUploadResponse>(`/projects/${projectId}/assets/${assetId}`, token, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
  })

export const detachAsset = (token: string, projectId: string, assetId: string) =>
  apiRequest<void>(`/projects/${projectId}/assets/${assetId}`, token, { method: 'DELETE' })

export const checkAssetIntegrity = (token: string, assetId: string) =>
  apiRequest<AssetIntegrity>(`/assets/${assetId}/integrity`, token)

export const getAssetMetadata = (token: string, assetId: string, signal?: AbortSignal) =>
  apiRequest<AssetUserMetadata>(`/assets/${assetId}/metadata`, token, { signal })

export const saveAssetMetadata = (token: string, assetId: string, description: string | null, revision: number) =>
  apiRequest<AssetUserMetadata>(`/assets/${assetId}`, token, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json', 'If-Match': `"rev-${revision}"` },
    body: JSON.stringify({ description }),
  })
