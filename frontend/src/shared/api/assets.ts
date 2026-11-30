import { ApiError, apiRequest } from './client'
import type { AssetPage, AssetQuery, AssetUploadResponse, BatchUploadResponse } from '../types/assets'

function queryString(query: AssetQuery): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  return params.size ? '?' + params.toString() : ''
}

/** Always send the bearer token in a header; never in an image URL. */
export function listAssets(token: string, query: AssetQuery): Promise<AssetPage> {
  const { project_id: projectId, ...filters } = query
  const path = projectId ? `/projects/${projectId}/assets` : '/assets'
  return apiRequest<AssetPage>(path + queryString(filters), token)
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
  kind: 'file' | 'thumbnail',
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
