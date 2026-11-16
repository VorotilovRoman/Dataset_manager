export interface StorageStatus {
  mode: 'sql' | 's3'
  provider: string
  state: string
  schema_version: number
  records_count: number
  blobs_count: number
  details: Record<string, string>
}

export interface SelfTestResult {
  ok: boolean
  checks: string[]
  metadata_valid: boolean
  binary_valid: boolean
  sha256: string
}
