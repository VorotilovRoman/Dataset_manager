export type TaskKind = 'classification' | 'detection' | 'mixed'
export type AnnotationState = 'unstarted' | 'empty' | 'annotated'
export interface Geometry { x: number; y: number; width: number; height: number }
export interface ImageLabel { class_id: string }
export interface Box { id: string; class_id: string; kind: 'bbox'; geometry: Geometry }
export interface Snapshot { id: string; code: string; name: string; color_hex: string; kind: 'image' | 'object' | 'both'; class_revision: number }
export interface AnnotationSet {
  id: string; project_id: string; asset_id: string; name: string; task_kind: TaskKind
  latest_revision_id: string | null; latest_revision_no: number | null
  state: AnnotationState; is_editable: boolean; created_at: string; updated_at: string
}
export interface RevisionSummary {
  id: string; set_id: string; revision_no: number; parent_revision_id: string | null
  created_at: string; status: 'saved'; image_label_count: number; object_count: number; operation_id: string | null
}
export interface Revision extends RevisionSummary {
  image_labels: ImageLabel[]; objects: Box[]; classes_snapshot: Snapshot[]
}
export interface SaveRevision { base_revision_id: string | null; operation_id: string; image_labels: ImageLabel[]; objects: Box[] }
