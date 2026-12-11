import type { SelfTestResult, StorageStatus } from '../types/storage'

interface ErrorResponse {
  error?: { code?: string; message?: string }
  request_id?: string
}

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public requestId?: string) {
    super(message + (requestId ? ` · request_id: ${requestId}` : ''))
    this.name = 'ApiError'
  }
}

export async function apiRequest<T>(path: string, token: string, init: RequestInit = {}, onResponse?: (response: Response) => void): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    ...init,
    headers: { Authorization: `Bearer ${token}`, ...(init.headers || {}) },
  })
  if (!res.ok) {
    let error: ErrorResponse | null = null
    try { error = await res.json() as ErrorResponse } catch { /* unexpected server payload */ }
    throw new ApiError(res.status, error?.error?.code || '', error?.error?.message || `HTTP ${res.status}`, error?.request_id)
  }
  onResponse?.(res)
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const getStorageStatus = (token: string, signal?: AbortSignal) => apiRequest<StorageStatus>('/storage/status', token, { signal })
export const runSelfTest = (token: string) => apiRequest<SelfTestResult>('/storage/self-test', token, { method: 'POST' })
