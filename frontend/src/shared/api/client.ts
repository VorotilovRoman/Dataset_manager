import type { SelfTestResult, StorageStatus } from '../types/storage'

interface ErrorResponse {
  error?: { code?: string; message?: string }
  request_id?: string
}

async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    ...init,
    headers: { Authorization: `Bearer ${token}`, ...(init.headers || {}) },
  })
  if (!res.ok) {
    let error: ErrorResponse | null = null
    try { error = await res.json() as ErrorResponse } catch { /* backend unreachable */ }
    const message = error?.error?.message || `HTTP ${res.status}`
    throw new Error(`${message}${error?.request_id ? ` · request_id: ${error.request_id}` : ''}`)
  }
  return res.json() as Promise<T>
}

export const getStorageStatus = (token: string) => request<StorageStatus>('/storage/status', token)
export const runSelfTest = (token: string) => request<SelfTestResult>('/storage/self-test', token, { method: 'POST' })
