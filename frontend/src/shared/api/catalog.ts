import { apiRequest } from './client'
import type { CatalogClass, CatalogPage, CatalogQuery, ClassInput, Domain, DomainInput, Project, ProjectInput } from '../types/catalog'

function params<T extends object>(query: T): string {
  const search = new URLSearchParams()
  Object.entries(query).forEach(([key, value]) => { if (value !== undefined && value !== '') search.set(key, String(value)) })
  return '?' + search.toString()
}
function json(method: string, payload: object, revision?: number): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json', ...(revision ? { 'If-Match': `"rev-${revision}"` } : {}) }, body: JSON.stringify(payload) }
}
function deleting(revision: number): RequestInit { return { method: 'DELETE', headers: { 'If-Match': `"rev-${revision}"` } } }

export const listDomains = (token: string, query: CatalogQuery = {}) => apiRequest<CatalogPage<Domain>>('/domains' + params(query), token)
export const createDomain = (token: string, input: DomainInput) => apiRequest<Domain>('/domains', token, json('POST', input))
export const updateDomain = (token: string, record: Domain, input: DomainInput) => apiRequest<Domain>(`/domains/${record.id}`, token, json('PATCH', input, record.revision))
export const deleteDomain = (token: string, record: Domain) => apiRequest<void>(`/domains/${record.id}`, token, deleting(record.revision))

export const listProjects = (token: string, query: CatalogQuery & { domain_id?: string } = {}, signal?: AbortSignal) =>
  apiRequest<CatalogPage<Project>>('/projects' + params(query), token, { signal })
export const createProject = (token: string, input: ProjectInput) => apiRequest<Project>('/projects', token, json('POST', input))
export const updateProject = (token: string, record: Project, input: ProjectInput) => apiRequest<Project>(`/projects/${record.id}`, token, json('PATCH', input, record.revision))
export const deleteProject = (token: string, record: Project) => apiRequest<void>(`/projects/${record.id}`, token, deleting(record.revision))

export const listClasses = (token: string, projectId: string, query: CatalogQuery & { include_inactive?: boolean } = {}) =>
  apiRequest<CatalogPage<CatalogClass>>(`/projects/${projectId}/classes` + params(query), token)
export const createClass = (token: string, projectId: string, input: ClassInput) =>
  apiRequest<CatalogClass>(`/projects/${projectId}/classes`, token, json('POST', input))
export const updateClass = (token: string, record: CatalogClass, input: ClassInput) =>
  apiRequest<CatalogClass>(`/classes/${record.id}`, token, json('PATCH', input, record.revision))
export const archiveClass = (token: string, record: CatalogClass) =>
  apiRequest<void>(`/classes/${record.id}`, token, deleting(record.revision))

async function allPages<T>(fetchPage: (query: CatalogQuery) => Promise<CatalogPage<T>>, sort: string): Promise<T[]> {
  const values: T[] = []
  for (;;) {
    const page = await fetchPage({ limit: 100, offset: values.length, sort })
    values.push(...page.items)
    if (values.length >= page.total) return values
    if (!page.items.length) throw new Error('Каталог вернул неполную страницу')
  }
}
export const allDomains = (token: string) => allPages(query => listDomains(token, query), 'name')
export const allProjects = (token: string, signal?: AbortSignal) => allPages(query => listProjects(token, query, signal), 'name')

export const allClasses = (token: string, projectId: string) => allPages(query => listClasses(token, projectId, { ...query, include_inactive: true }), 'code')
