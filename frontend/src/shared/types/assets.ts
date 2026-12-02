/** Stage 3 Asset REST response types shared by SQLite, PostgreSQL and S3. */
export interface Asset {
  id: string
  original_filename: string
  sha256: string
  byte_size: number
  mime_type: string
  width: number
  height: number
  channels: number
  bit_depth: number
  frame_count: number
  source_mode: string
  created_at: string
}
export interface AssetListItem {
  asset: Asset
  project_id: string | null
  display_name: string | null
  added_at: string | null
  annotation_summary?: { state: 'unstarted' | 'empty' | 'annotated'; set_count: number; saved_set_count: number }
}
export interface AssetPage {
  items: AssetListItem[]
  total: number
  limit: number
  offset: number
}
export interface AssetQuery {
  project_id?: string
  limit?: number
  offset?: number
  q?: string
  mime_type?: string
  created_from?: string
  created_to?: string
  class_id?: string
  annotation_state?: 'unstarted' | 'empty' | 'annotated'
  include_annotation_summary?: boolean
  sort?: string
}
export interface AssetUploadResponse {
  asset: Asset
  project_id: string
  asset_created: boolean
  link_created: boolean
}
export interface BatchUploadItem {
  index: number
  filename: string
  status: 'created' | 'linked' | 'already_linked' | 'error'
  asset: Asset | null
  asset_created: boolean
  link_created: boolean
  error: { code: string; message: string; status: number } | null
}
export interface BatchUploadResponse {
  project_id: string
  total: number
  success: number
  failed: number
  items: BatchUploadItem[]
}

export interface AssetMembership {
  project_id: string
  project_name: string
  display_name: string | null
  added_at: string
}
export interface AssetIntegrity {
  ok: boolean
  asset_id: string
  sha256: string
  memberships: number
}

export interface AssetUserMetadata {
  asset_id: string
  description: string | null
  revision: number
}
