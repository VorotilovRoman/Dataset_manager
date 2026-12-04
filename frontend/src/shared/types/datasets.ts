import type { Snapshot } from './annotations'
import type { CatalogPage } from './catalog'

export const splits = ['train', 'val', 'test', 'unassigned'] as const
export type Split = typeof splits[number]
export interface Dataset {
  id: string; project_id: string; name: string; description: string | null
  revision: number; deleted_at: string | null; created_at: string; updated_at: string
}
export interface SplitSpec { train: number; val: number; test: number; seed: string }
export interface Version {
  id: string; dataset_id: string; version_no: number; state: 'draft' | 'published'
  revision: number; created_at: string; published_at: string | null
  split_provenance: (SplitSpec & { algorithm: string }) | null
  classes_snapshot: Snapshot[]
  publication: { operation_id: string; allow_unannotated: boolean; content_sha256: string } | null
}
export interface Item { asset_id: string; annotation_revision_id: string | null; split: Split }
export interface ItemsPage extends CatalogPage<Item> { revision: number }
export interface Validation {
  version_id: string; revision: number; allow_unannotated: boolean; valid: boolean; total: number
  split_counts: Record<Split, number>; annotation_counts: Record<string, number>
  issues: { code: string; severity: 'error' | 'warning'; asset_id: string | null; class_id: string | null; split: Split | null }[]
  classes_snapshot: Snapshot[]
}
export interface Counts { images: number; image_labels: number; bboxes: number }
export interface Totals extends Counts { unstarted: number; empty: number; annotated: number; original_bytes: number }
export interface Stats {
  version_id: string; revision: number; state: Version['state']; totals: Totals
  splits: Record<Split, Totals>; classes: (Counts & { class_id: string; splits: Record<Split, Counts> })[]
}
export interface PublishCommand { expected_revision: number; allow_unannotated: boolean; operation_id: string }
