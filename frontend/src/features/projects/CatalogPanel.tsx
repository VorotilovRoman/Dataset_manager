import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { AlertCircle, Archive, ChevronLeft, ChevronRight, Edit3, Plus, RefreshCw, Search, Trash2, X } from 'lucide-react'
import { ApiError } from '../../shared/api/client'
import {
  allDomains, allProjects, archiveClass, createClass, createDomain, createProject,
  deleteDomain, deleteProject, listClasses, listDomains, listProjects,
  updateClass, updateDomain, updateProject,
} from '../../shared/api/catalog'
import type {
  CatalogClass, CatalogPage, CatalogSection, ClassInput, ClassKind,
  Domain, DomainInput, Project, ProjectInput,
} from '../../shared/types/catalog'

type RecordItem = Domain | Project | CatalogClass
type Dialog = { action: 'create' | 'edit' | 'delete'; record?: RecordItem }
const PAGE_SIZE = 20
const kindNames: Record<ClassKind, string> = { image: 'Изображение', object: 'Объект', both: 'Оба' }
const titles: Record<CatalogSection, string> = { domains: 'Предметные области', projects: 'Проекты', classes: 'Классы проекта' }

function failure(error: unknown): string {
  if (error instanceof ApiError && error.status === 412) {
    return 'Конфликт версий (412): запись изменена другим клиентом. Закройте форму и обновите список. Изменения не перезаписаны.'
  }
  if (error instanceof ApiError && error.status === 409) return 'Конфликт (409): ' + error.message
  if (error instanceof ApiError && error.status === 428) return 'Отсутствует ревизия изменения. Обновите список.'
  if (error instanceof Error) return error.message
  return 'Неизвестная ошибка при обращении к API'
}
function isDomain(item: RecordItem): item is Domain { return 'parent_id' in item }
function isProject(item: RecordItem): item is Project { return 'domain_id' in item }
function isClass(item: RecordItem): item is CatalogClass { return 'project_id' in item }

interface Props { token: string; initialSection?: CatalogSection }
export default function CatalogPanel({ token, initialSection = 'projects' }: Props) {
  const [section, setSection] = useState<CatalogSection>(initialSection)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('')
  const [offset, setOffset] = useState(0)
  const [projectId, setProjectId] = useState('')
  const [domainFilter, setDomainFilter] = useState('')
  const [includeInactive, setIncludeInactive] = useState(false)
  const [sort, setSort] = useState('name')
  const [page, setPage] = useState<CatalogPage<RecordItem> | null>(null)
  const [domains, setDomains] = useState<Domain[]>([])
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [dialog, setDialog] = useState<Dialog | null>(null)
  const [version, setVersion] = useState(0)

  const reload = useCallback(() => {
    // Invalidate the old revision immediately, not in the subsequent effect.
    // Otherwise a fast edit after Refresh can reopen a stale record.
    setPage(null)
    setLoading(true)
    setVersion(value => value + 1)
  }, [])
  const choose = (next: CatalogSection) => {
    setSection(next); setOffset(0); setFilter(''); setQuery(''); setError(''); setNotice(''); setDialog(null)
    setSort(next === 'classes' ? 'code' : 'name')
  }
  useEffect(() => {
    let live = true
    if (!token) { setDomains([]); setProjects([]); return }
    Promise.all([allDomains(token), allProjects(token)])
      .then(([d, p]) => { if (live) { setDomains(d); setProjects(p) } })
      .catch(e => { if (live) setError(failure(e)) })
    return () => { live = false }
  }, [token, version])

  useEffect(() => {
    let live = true
    if (!token) { setPage(null); setLoading(false); return }
    if (section === 'classes' && !projectId) { setPage(null); setLoading(false); return }
    const params = { limit: PAGE_SIZE, offset, q: filter, sort }
    setLoading(true); setError('')
    const promise = section === 'domains' ? listDomains(token, params)
      : section === 'projects' ? listProjects(token, { ...params, domain_id: domainFilter || undefined })
      : listClasses(token, projectId, { ...params, include_inactive: includeInactive })
    promise.then(data => { if (live) setPage(data) })
      .catch(e => { if (live) { setError(failure(e)); setPage(null) } })
      .finally(() => { if (live) setLoading(false) })
    return () => { live = false }
  }, [token, section, projectId, domainFilter, includeInactive, offset, sort, filter, version])

  function afterSave(message: string) {
    setDialog(null); setNotice(message); setOffset(0); reload()
  }
  const domainName = (id: string | null) => id ? domains.find(item => item.id === id)?.name || 'Область не найдена' : 'Без области'
  const selectedProject = projects.find(project => project.id === projectId)

  return <div className="catalog-view">
    <div className="page-heading">
      <div className="eyebrow">ПРЕДМЕТНЫЙ КАТАЛОГ · ЭТАП 2.5</div>
      <h1>Управление каталогом</h1>
      <p>Области, проекты и классы хранятся на выбранном серверном профиле. Все изменения проходят через REST API.</p>
    </div>
    <div className="catalog-tabs" role="tablist" aria-label="Раздел каталога">
      {(['domains', 'projects', 'classes'] as CatalogSection[]).map(name =>
        <button role="tab" aria-selected={section === name} className={section === name ? 'selected' : ''}
          key={name} onClick={() => choose(name)}>{titles[name]}</button>)}
    </div>
    {!token ? <div className="empty-state"><h2>Подключитесь к API</h2><p>Для работы с каталогом требуется API_TOKEN.</p></div> :
      <section className="panel catalog-panel">
        <div className="catalog-panel-heading">
          <div><h2>{titles[section]}</h2><p>{section === 'classes' ? 'Классы принадлежат выбранному проекту' : 'Создание, поиск, редактирование и управление записями'}</p></div>
          <div className="catalog-actions">
            <button className="button subtle" onClick={reload} disabled={loading} aria-label="Обновить каталог"><RefreshCw size={15} /> Обновить</button>
            <button className="button primary" onClick={() => setDialog({ action: 'create' })} disabled={section === 'classes' && !selectedProject}><Plus size={16} /> Создать</button>
          </div>
        </div>
        <form className="catalog-filters" onSubmit={event => { event.preventDefault(); setOffset(0); setFilter(query.trim()) }}>
          <label className="catalog-search"><Search size={17} /><input aria-label="Поиск в каталоге" value={query} maxLength={200} placeholder="Поиск по названию или коду" onChange={e => setQuery(e.target.value)} /></label>
          <button type="submit" className="button subtle">Найти</button>
          {section === 'projects' && <select aria-label="Фильтр по области" value={domainFilter} onChange={e => { setDomainFilter(e.target.value); setOffset(0) }}>
            <option value="">Все области</option>{domains.map(d => <option value={d.id} key={d.id}>{d.name}</option>)}
          </select>}
          {section === 'classes' && <select aria-label="Выбранный проект" value={projectId} onChange={e => { setProjectId(e.target.value); setOffset(0) }}>
            <option value="">Выберите проект</option>{projects.map(p => <option value={p.id} key={p.id}>{p.name} ({p.slug})</option>)}
          </select>}
          {section === 'classes' && <label className="catalog-checkbox"><input type="checkbox" checked={includeInactive} onChange={e => { setIncludeInactive(e.target.checked); setOffset(0) }}/> Показывать архивные</label>}
          <select aria-label="Сортировка" value={sort} onChange={e => { setSort(e.target.value); setOffset(0) }}>
            {section === 'classes'
              ? <><option value="code">Код: А–Я</option><option value="-code">Код: Я–А</option><option value="name">Название: А–Я</option></>
              : <><option value="name">Название: А–Я</option><option value="-name">Название: Я–А</option><option value="-created_at">Сначала новые</option><option value="created_at">Сначала старые</option></>}
          </select>
        </form>
        {error && <div className="alert" role="alert"><AlertCircle size={16}/>{error}</div>}
        {notice && <div className="catalog-notice" role="status">{notice}</div>}
        {section === 'classes' && !projectId ? <div className="catalog-empty">Выберите проект, чтобы просмотреть его классы.</div> :
          loading && !page ? <div className="loading-line">Загрузка каталога…</div> :
          !page || !page.items.length ? <div className="catalog-empty">{loading ? 'Обновление…' : 'Записи не найдены. Создайте первую или измените фильтры.'}</div> :
          <div className="catalog-table-scroll"><table className="catalog-table">
            <thead><tr><th>Название</th><th>{section === 'classes' ? 'Код' : 'Slug'}</th><th>{section === 'classes' ? 'Тип / цвет' : 'Предметная область'}</th><th>Статус</th><th>Действия</th></tr></thead>
            <tbody>{page.items.map(item => <tr key={item.id}>
              <td><strong>{item.name}</strong>{'description' in item && item.description && <small>{item.description}</small>}</td>
              <td><code>{isClass(item) ? item.code : item.slug}</code></td>
              <td>{isClass(item) ? <span className="catalog-kind"><span className="catalog-color" style={{ background: item.color_hex }} />{kindNames[item.kind]}</span> :
                isProject(item) ? domainName(item.domain_id) : domainName(item.parent_id)}</td>
              <td>{isClass(item) ? item.is_active ? 'Активен' : 'Архив' : `Рев. ${item.revision}`}</td>
              <td><div className="catalog-row-actions">
                <button aria-label={`Изменить ${item.name}`} title="Изменить" disabled={loading || (isClass(item) && !item.is_active)} onClick={() => setDialog({ action: 'edit', record: item })}><Edit3 size={15}/></button>
                <button aria-label={`${section === 'classes' ? 'Архивировать' : 'Удалить'} ${item.name}`} title={section === 'classes' ? 'Архивировать' : 'Удалить'} disabled={loading || (isClass(item) && !item.is_active)} onClick={() => setDialog({ action: 'delete', record: item })}>{section === 'classes' ? <Archive size={15}/> : <Trash2 size={15}/>}</button>
                {isProject(item) && <button onClick={() => { setProjectId(item.id); choose('classes') }} title="Классы проекта" aria-label={`Открыть классы ${item.name}`}>Классы</button>}
              </div></td>
            </tr>)}</tbody>
          </table></div>}
        <div className="catalog-pagination">
          <span>Всего: <b>{page?.total ?? 0}</b>{loading && ' · Обновление…'}</span>
          <div><button className="button subtle small" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}><ChevronLeft size={15}/> Назад</button>
          <span>{Math.floor(offset / PAGE_SIZE) + 1} / {Math.max(1, Math.ceil((page?.total ?? 0) / PAGE_SIZE))}</span>
          <button className="button subtle small" disabled={loading || !page || offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>Далее <ChevronRight size={15}/></button></div>
        </div>
      </section>}
    {dialog && token && <CatalogDialog key={dialog.record?.id || 'create'} token={token} section={section} dialog={dialog}
      domains={domains} projects={projects} projectId={projectId} onClose={() => setDialog(null)} onSaved={afterSave}/>}
  </div>
}

function CatalogDialog({ token, section, dialog, domains, projects, projectId, onClose, onSaved }: {
  token: string; section: CatalogSection; dialog: Dialog; domains: Domain[]; projects: Project[]; projectId: string
  onClose: () => void; onSaved: (message: string) => void
}) {
  const item = dialog.record
  const editing = dialog.action === 'edit'
  const removing = dialog.action === 'delete'
  const [name, setName] = useState(item?.name ?? '')
  const [slug, setSlug] = useState(item && !isClass(item) ? item.slug : '')
  const [description, setDescription] = useState(item && !isClass(item) ? item.description ?? '' : '')
  const [relation, setRelation] = useState(item && isDomain(item) ? item.parent_id ?? '' : item && isProject(item) ? item.domain_id ?? '' : '')
  const [code, setCode] = useState(item && isClass(item) ? item.code : '')
  const [kind, setKind] = useState<ClassKind>(item && isClass(item) ? item.kind : 'object')
  const [color, setColor] = useState(item && isClass(item) ? item.color_hex : '#3366CC')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [stale, setStale] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true); setError('')
    try {
      if (removing && item) {
        if (isClass(item)) await archiveClass(token, item)
        else if (isDomain(item)) await deleteDomain(token, item)
        else await deleteProject(token, item)
      } else if (section === 'classes') {
        const input: ClassInput = { name: name.trim(), code: code.trim(), color_hex: color, kind }
        if (editing && item && isClass(item)) await updateClass(token, item, input)
        else await createClass(token, projectId, input)
      } else if (section === 'domains') {
        const input: DomainInput = { name: name.trim(), slug: slug.trim().toLowerCase(), description: description.trim() || null, parent_id: relation || null }
        if (editing && item && isDomain(item)) await updateDomain(token, item, input)
        else await createDomain(token, input)
      } else {
        const input: ProjectInput = { name: name.trim(), slug: slug.trim().toLowerCase(), description: description.trim() || null, domain_id: relation || null }
        if (editing && item && isProject(item)) await updateProject(token, item, input)
        else await createProject(token, input)
      }
      onSaved(removing ? 'Операция завершена.' : editing ? 'Изменения сохранены.' : 'Запись создана.')
    } catch (e) {
      setError(failure(e))
      setStale(e instanceof ApiError && (e.status === 412 || e.status === 428))
    } finally { setBusy(false) }
  }

  return <div className="dialog-backdrop" role="presentation">
    <form className="catalog-dialog" role="dialog" aria-modal="true" aria-label={removing ? 'Подтверждение удаления' : editing ? 'Редактирование записи' : 'Новая запись'} onSubmit={e => { void submit(e) }}>
      <div className="catalog-dialog-title"><h2>{removing ? section === 'classes' ? 'Архивировать класс?' : 'Удалить запись?' : editing ? 'Редактирование' : 'Создание'} · {titles[section]}</h2><button type="button" className="icon-button" aria-label="Закрыть" disabled={busy} onClick={onClose}><X size={19}/></button></div>
      {removing ? <p className="catalog-warning">{section === 'projects' ? 'Проект будет удалён логически и исчезнет из активного списка.' : section === 'classes' ? 'Класс будет архивирован. Восстановление через этот интерфейс пока не предусмотрено.' : 'Область можно удалить только при отсутствии связанных проектов и дочерних областей.'} Подтвердите действие для «{name}».</p> :
        <div className="catalog-form-grid">
          <label>Название<input required maxLength={200} value={name} onChange={e => setName(e.target.value)} autoFocus /></label>
          {section === 'classes' ? <>
            <label>Код<input required maxLength={100} pattern="[A-Za-z0-9_-]+" title="Латинские буквы, цифры, дефис, подчёркивание" value={code} onChange={e => setCode(e.target.value)}/></label>
            <label>Тип класса<select aria-label="Тип класса" value={kind} onChange={e => setKind(e.target.value as ClassKind)}><option value="image">Изображение</option><option value="object">Объект</option><option value="both">Оба</option></select></label>
            <label>Цвет<input aria-label="Цвет класса" type="color" value={color} onChange={e => setColor(e.target.value)}/></label>
          </> : <>
            <label>Slug<input required maxLength={200} pattern="[a-z0-9]+(-[a-z0-9]+)*" title="Латинские строчные буквы, цифры, слова через дефис" value={slug} onChange={e => setSlug(e.target.value)}/></label>
            <label>{section === 'domains' ? 'Родительская область' : 'Предметная область'}
              <select value={relation} onChange={e => setRelation(e.target.value)}>
                <option value="">Без привязки</option>
                {domains.filter(d => !(section === 'domains' && item && d.id === item.id)).map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </label>
            <label className="catalog-span">Описание<textarea maxLength={2000} rows={3} value={description} onChange={e => setDescription(e.target.value)}/></label>
          </>}
        </div>}
      {section === 'classes' && !removing && <p className="catalog-help">Проект: {projects.find(p => p.id === projectId)?.name ?? 'Не выбран'}</p>}
      {error && <div className="alert" role="alert"><AlertCircle size={16}/>{error}</div>}
      {stale && <p className="catalog-help">При конфликте закройте форму и нажмите «Обновить». Повторное сохранение устаревшей ревизии запрещено.</p>}
      <div className="dialog-actions"><button type="button" className="button subtle" onClick={onClose} disabled={busy}>Отмена</button>
        <button type="submit" className="button primary" disabled={busy || stale || (!removing && !name.trim())}>{busy ? 'Обработка…' : removing ? 'Подтвердить' : 'Сохранить'}</button></div>
    </form>
  </div>
}
