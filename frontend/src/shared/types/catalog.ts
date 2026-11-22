export interface CatalogPage<T> { items: T[]; total: number; limit: number; offset: number }
export interface Domain { id: string; parent_id: string | null; name: string; slug: string; description: string | null; revision: number; created_at: string }
export interface Project { id: string; domain_id: string | null; name: string; slug: string; description: string | null; revision: number; created_at: string; updated_at: string }
export type ClassKind = 'image' | 'object' | 'both'
export interface CatalogClass { id: string; project_id: string; name: string; code: string; color_hex: string; kind: ClassKind; is_active: boolean; revision: number }
export type CatalogSection = 'domains' | 'projects' | 'classes'
export type DomainInput = Pick<Domain, 'name' | 'slug' | 'description' | 'parent_id'>
export type ProjectInput = Pick<Project, 'name' | 'slug' | 'description' | 'domain_id'>
export type ClassInput = Pick<CatalogClass, 'name' | 'code' | 'color_hex' | 'kind'>
export interface CatalogQuery { limit?: number; offset?: number; q?: string; sort?: string }
