import { useCallback, useEffect, useRef, useState, type FormEvent, type PointerEvent } from 'react'
import { AlertCircle, ChevronLeft, ChevronRight, Download, LoaderCircle, Maximize2, RefreshCw, Search, Upload, X, ZoomIn, ZoomOut } from 'lucide-react'
import { allProjects, allClasses } from '../../shared/api/catalog'
import { assetBinary, listAssets, uploadAssets, verifiedAssetOriginal, listMemberships, attachAsset, detachAsset, checkAssetIntegrity, getAssetMetadata, saveAssetMetadata } from '../../shared/api/assets'
import AssetPreview from '../../shared/components/AssetPreview'
import type { Asset, AssetListItem, AssetPage, AssetQuery, BatchUploadResponse, AssetMembership } from '../../shared/types/assets'
import type { Project, CatalogClass } from '../../shared/types/catalog'

const PAGE_SIZE = 20
const IMAGE_TYPES = 'image/png,image/jpeg,image/tiff,image/webp,.tif,.tiff'
const TRANSFER_TIMEOUT_MS = 300_000
// Abort stops browser I/O, not a POST already committed by the server.
const CANCELLATION_NOTE = 'Передача отменена на клиенте. Сервер мог сохранить файл; обновите галерею.'
const MIME_OPTIONS = [
  { value: '', text: 'Все форматы' },
  { value: 'image/png', text: 'PNG' },
  { value: 'image/jpeg', text: 'JPEG' },
  { value: 'image/tiff', text: 'TIFF' },
  { value: 'image/webp', text: 'WebP' },
]

function message(error: unknown): string {
  return error instanceof Error ? error.message : 'Не удалось выполнить запрос'
}

function fileSize(bytes: number): string {
  return bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1)} МиБ`
    : `${Math.ceil(bytes / 1024)} КиБ`
}

/** Browser <img> cannot send Authorization headers: fetch a private blob. */
/** Full-pixel first-frame PNG display, independently of original download. */
function Viewer({ token, asset, onClose, projects, onChanged, onAnnotate }: {
  token: string; asset: Asset; onClose: () => void; projects: Project[]; onChanged: () => void; onAnnotate?: () => void
}) {
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const downloadControl = useRef<AbortController | null>(null)
  const stage = useRef<HTMLDivElement>(null)
  const [{ zoom, x, y }, setView] = useState({ zoom: 1, x: 0, y: 0 })
  const drag = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null)
  const [memberships, setMemberships] = useState<AssetMembership[]>([])
  const [membershipReady, setMembershipReady] = useState(false)
  const [targetProject, setTargetProject] = useState('')
  const [membershipBusy, setMembershipBusy] = useState(false)
  const [membershipError, setMembershipError] = useState('')
  const [integrity, setIntegrity] = useState('')
  const [description, setDescription] = useState('')
  const [metadataRevision, setMetadataRevision] = useState<number | null>(null)
  const [metadataBusy, setMetadataBusy] = useState(false)
  const [metadataNotice, setMetadataNotice] = useState('')
  const metadataLock = useRef(false)
  const membershipLock = useRef(false)
  const live = useRef(false)

  useEffect(() => {
    live.current = true
    const abort = new AbortController()
    setMembershipReady(false)
    listMemberships(token, asset.id, abort.signal)
      .then(data => {
        if (!abort.signal.aborted) {
          setMemberships(data.items); setMembershipReady(true)
        }
      })
      .catch(err => { if (!abort.signal.aborted) setMembershipError(message(err)) })
    getAssetMetadata(token, asset.id, abort.signal)
      .then(data => {
        if (!abort.signal.aborted) {
          setDescription(data.description ?? ''); setMetadataRevision(data.revision)
        }
      })
      .catch(err => { if (!abort.signal.aborted) setMetadataNotice(message(err)) })
    return () => { live.current = false; abort.abort() }
  }, [token, asset.id])

  async function updateDescription(reload: boolean) {
    if (metadataLock.current || (!reload && metadataRevision === null)) return
    metadataLock.current = true
    setMetadataBusy(true); setMetadataNotice('')
    try {
      const data = reload
        ? await getAssetMetadata(token, asset.id)
        : await saveAssetMetadata(token, asset.id, description || null, metadataRevision!)
      if (live.current) {
        setDescription(data.description ?? ''); setMetadataRevision(data.revision)
        setMetadataNotice(reload ? 'Описание обновлено с сервера' : 'Описание сохранено')
      }
    } catch (err) {
      if (live.current) setMetadataNotice(message(err) + '. Обновите описание перед повторной записью.')
    } finally {
      metadataLock.current = false
      if (live.current) setMetadataBusy(false)
    }
  }

  async function changeMembership(projectId: string, remove: boolean) {
    if (!projectId || membershipLock.current || !membershipReady) return
    if (remove && !window.confirm('Удалить только связь с проектом? Оригинал останется в хранилище.')) return
    membershipLock.current = true
    setMembershipBusy(true); setMembershipError(''); setIntegrity('')
    try {
      if (remove) await detachAsset(token, projectId, asset.id)
      else await attachAsset(token, projectId, asset.id)
      onChanged()
      const data = await listMemberships(token, asset.id)
      if (live.current) { setMemberships(data.items); setTargetProject('') }
    } catch (err) {
      if (live.current) setMembershipError(message(err))
      // Even an uncertain write must be reconciled; do not retry mutations.
      onChanged()
      try {
        const data = await listMemberships(token, asset.id)
        if (live.current) setMemberships(data.items)
      } catch { if (live.current) setMembershipReady(false) }
    } finally {
      membershipLock.current = false
      if (live.current) setMembershipBusy(false)
    }
  }

  async function verifyIntegrity() {
    if (membershipLock.current) return
    membershipLock.current = true
    setMembershipBusy(true); setMembershipError(''); setIntegrity('')
    try {
      const result = await checkAssetIntegrity(token, asset.id)
      if (live.current) setIntegrity(result.ok ? 'Проверка оригинала и миниатюры пройдена' : 'Проверка не пройдена')
    } catch (err) {
      if (live.current) setMembershipError(message(err))
    } finally {
      membershipLock.current = false
      if (live.current) setMembershipBusy(false)
    }
  }

  useEffect(() => {
    const abort = new AbortController()
    let blobUrl: string | null = null
    setUrl(null)
    setView({ zoom: 1, x: 0, y: 0 }); setError('')
    assetBinary(token, asset.id, 'display', abort.signal)
      .then(blob => {
        if (abort.signal.aborted) return
        blobUrl = URL.createObjectURL(blob)
        setUrl(blobUrl)
      })
      .catch(err => { if (!abort.signal.aborted) setError(message(err)) })
    return () => {
      abort.abort()
      if (blobUrl) URL.revokeObjectURL(blobUrl)
    }
  }, [token, asset.id])

  useEffect(() => () => { downloadControl.current?.abort() }, [])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  const reset = useCallback(() => {
    drag.current = null
    setView({ zoom: 1, x: 0, y: 0 })
  }, [])
  const zoomAt = useCallback((step: number, px = 0, py = 0) => {
    setView(old => {
      const next = Math.max(1, Math.min(8, old.zoom + step))
      if (next === 1) return { zoom: 1, x: 0, y: 0 }
      const ratio = next / old.zoom
      return { zoom: next, x: px + (old.x - px) * ratio, y: py + (old.y - py) * ratio }
    })
  }, [])

  useEffect(() => {
    const el = stage.current!
    function wheel(event: WheelEvent) {
      event.preventDefault()
      if (!event.deltaY || drag.current) return
      const rect = el.getBoundingClientRect()
      zoomAt(event.deltaY < 0 ? .25 : -.25,
        event.clientX - rect.left - rect.width / 2, event.clientY - rect.top - rect.height / 2)
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [zoomAt])

  function startDrag(event: PointerEvent<HTMLDivElement>) {
    if (event.button === 1) {
      event.preventDefault()
      reset()
      return
    }
    if (event.button !== 0 || zoom <= 1) return
    drag.current = { x: event.clientX, y: event.clientY, panX: x, panY: y }
    event.currentTarget.setPointerCapture(event.pointerId)
  }
  function dragImage(event: PointerEvent<HTMLDivElement>) {
    if (!drag.current) return
    const d = drag.current
    setView({ zoom, x: d.panX + event.clientX - d.x, y: d.panY + event.clientY - d.y })
  }

  function cancelDownload() {
    downloadControl.current?.abort()
    downloadControl.current = null
    setBusy(false)
    setError('Скачивание отменено на клиенте')
  }

  async function download() {
    if (downloadControl.current) return
    const control = new AbortController()
    downloadControl.current = control
    let timedOut = false
    const timer = window.setTimeout(() => {
      timedOut = true
      control.abort()
    }, TRANSFER_TIMEOUT_MS)
    setBusy(true); setError('')
    try {
      const blob = await verifiedAssetOriginal(token, asset, control.signal)
      if (control.signal.aborted) return
      const link = document.createElement('a')
      const objectUrl = URL.createObjectURL(blob)
      link.href = objectUrl
      link.download = asset.original_filename
      document.body.appendChild(link); link.click(); link.remove()
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1500)
    } catch (err) {
      if (control.signal.aborted) {
        if (downloadControl.current === control) {
          setError(timedOut ? 'Превышено время скачивания' : 'Скачивание отменено на клиенте')
        }
      } else {
        setError(message(err))
      }
    } finally {
      window.clearTimeout(timer)
      if (downloadControl.current === control) {
        downloadControl.current = null
        setBusy(false)
      }
    }
  }

  return <div className="gallery-dialog-backdrop" onMouseDown={event => {
    if (event.target === event.currentTarget) onClose()
  }}>
    <section className="gallery-viewer" role="dialog" aria-modal="true" aria-label={`Просмотр ${asset.original_filename}`}>
      <header className="gallery-viewer-header">
        <div className="gallery-file"><h2 title={asset.original_filename}>{asset.original_filename}</h2>
          <p>{asset.width} × {asset.height} · {asset.bit_depth} бит · {fileSize(asset.byte_size)}</p></div>
        <div className="gallery-viewer-controls">
          <button className="button subtle" onClick={() => zoomAt(-.25)} aria-label="Уменьшить масштаб"><ZoomOut size={17}/></button>
          <span title="100% — снимок целиком" aria-live="polite">{Math.round(zoom * 100)}%</span>
          <button className="button subtle" onClick={() => zoomAt(.25)} aria-label="Увеличить масштаб"><ZoomIn size={17}/></button>
          <button className="button subtle" onClick={reset} title="Вписать в окно" aria-label="Сбросить масштаб"><Maximize2 size={17}/></button>
          <button className="button primary" onClick={() => void download()} disabled={busy}>
            <Download size={17}/> Скачать оригинал
          </button>
          {busy && <button className="button subtle" aria-label="Отменить скачивание" onClick={cancelDownload}>
            <X size={17}/> Отменить скачивание
          </button>}
          {onAnnotate && <button className="button subtle" disabled={metadataBusy || busy} onClick={onAnnotate}>Разметить</button>}
          <button className="button subtle gallery-close" onClick={onClose} aria-label="Закрыть просмотр"><X size={18}/></button>
        </div>
      </header>
      {error && <div className="alert" role="alert"><AlertCircle size={16}/>{error}</div>}
      <div className="gallery-viewer-body">
        <div className="gallery-image-stage" ref={stage} onAuxClick={e => e.preventDefault()} onPointerDown={startDrag}
             onPointerMove={dragImage} onPointerUp={() => { drag.current = null }}
             onPointerCancel={() => { drag.current = null }} onDoubleClick={reset}
             style={{ cursor: zoom > 1 ? 'grab' : 'default' }}>
          {url ? <img src={url} alt={asset.original_filename} draggable={false}
            style={{ transform: `translate(${x}px, ${y}px) scale(${zoom})` }} /> :
            <span>{error ? 'Не удалось открыть изображение' : 'Загрузка изображения…'}</span>}
        </div>
        <aside className="gallery-properties" aria-label="Свойства изображения">
          <details className="gallery-memberships" open>
            <summary>Принадлежность к проектам</summary>
            {membershipError && <p role="status">{membershipError}</p>}
            {!membershipReady && <p>Список принадлежностей пока недоступен.</p>}
            {memberships.map(item => <div className="gallery-project-row" key={item.project_id}>
              <span>{item.project_name}{item.display_name ? ' — ' + item.display_name : ''} </span>
              <button className="button subtle" type="button" disabled={membershipBusy || !membershipReady}
                aria-label={`Отвязать от ${item.project_name}`}
                onClick={() => void changeMembership(item.project_id, true)}>Отвязать</button>
            </div>)}
            <label>Добавить в проект <select aria-label="Добавить в проект" value={targetProject}
              disabled={membershipBusy || !membershipReady} onChange={event => setTargetProject(event.target.value)}>
              <option value="">Выберите проект</option>
              {projects.filter(p => !memberships.some(m => m.project_id === p.id))
                .map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select></label>
            <button className="button subtle" type="button" disabled={membershipBusy || !membershipReady || !targetProject}
              onClick={() => void changeMembership(targetProject, false)}>Привязать изображение</button>
          </details>
          <div className="gallery-integrity">
            <button className="button subtle" type="button" disabled={membershipBusy}
              onClick={() => void verifyIntegrity()}>Проверить целостность</button>
            {integrity && <p role="status">{integrity}</p>}
          </div>
          <details className="gallery-metadata">
            <summary>Пользовательское описание</summary>
            <label>Описание изображения <textarea aria-label="Описание изображения" maxLength={4000}
              value={description} disabled={metadataBusy || metadataRevision === null}
              onChange={event => setDescription(event.target.value)}/></label>
            <button className="button subtle" type="button" disabled={metadataBusy || metadataRevision === null}
              onClick={() => void updateDescription(false)}>Сохранить описание</button>
            <button className="button subtle" type="button" disabled={metadataBusy}
              onClick={() => void updateDescription(true)}>Обновить описание</button>
            {metadataNotice && <p role="status">{metadataNotice}</p>}
          </details>
          <p className="gallery-display-note">Показан первый кадр. Высокая разрядность нормализуется только для просмотра. Оригинал не изменён.</p>
        </aside>
      </div>
      <footer className="gallery-viewer-footer">Колесо — масштаб у курсора · Перетаскивание — панорама · Средняя кнопка или двойной щелчок — сброс · Esc — закрыть</footer>
    </section>
  </div>
}

interface Props { token: string; onAnnotate?: (projectId: string, asset: Asset) => void }
export default function AssetsPanel({ token, onAnnotate }: Props) {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [classes, setClasses] = useState<CatalogClass[]>([])
  const [classFilter, setClassFilter] = useState('')
  const [annotationFilter, setAnnotationFilter] = useState<NonNullable<AssetQuery['annotation_state']> | ''>('')
  const annotationStates = { unstarted: 'Не начата', empty: 'Пустая', annotated: 'Размечено' }
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [mime, setMime] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [sort, setSort] = useState('-created_at')
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<AssetPage | null>(null)
  const [version, setVersion] = useState(0)
  const [loading, setLoading] = useState(false)
  const [uploading, setUploading] = useState(false)
  const uploadControl = useRef<AbortController | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [uploadReport, setUploadReport] = useState<string[]>([])
  const [selected, setSelected] = useState<Asset | null>(null)
  const refresh = useCallback(() => setVersion(value => value + 1), [])
  const closeViewer = useCallback(() => setSelected(null), [])
  useEffect(() => () => { uploadControl.current?.abort() }, [])
  useEffect(() => { setSelected(null) }, [token])

  useEffect(() => {
    let active = true
    if (!token) { setProjects([]); return }
    allProjects(token)
      .then(data => { if (active) setProjects(data) })
      .catch(err => { if (active) setError(message(err)) })
    return () => { active = false }
  }, [token, version])

  useEffect(() => {
    let active = true
    setClasses([])
    if (token && projectId) allClasses(token, projectId)
      .then(rows => { if (active) setClasses(rows) })
      .catch(err => { if (active) setError(message(err)) })
    return () => { active = false }
  }, [token, projectId, version])

  useEffect(() => {
    let active = true
    const controller = new AbortController()
    if (!token) { setPage(null); return }
    setError(''); setPage(null); setLoading(true)
    const query: AssetQuery = {
      project_id: projectId || undefined, limit: PAGE_SIZE, offset,
      q: search, mime_type: mime, sort,
      class_id: projectId && classFilter ? classFilter : undefined,
      annotation_state: projectId && annotationFilter ? annotationFilter : undefined,
      include_annotation_summary: projectId ? true : undefined,
      created_from: fromDate ? fromDate + 'T00:00:00Z' : undefined,
      created_to: toDate ? toDate + 'T23:59:59.999999Z' : undefined,
    }
    listAssets(token, query, controller.signal)
      .then(data => { if (active) setPage(data) })
      .catch(err => { if (active) { setPage(null); setError(message(err)) } })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false; controller.abort() }
  }, [token, projectId, offset, search, mime, sort, version, fromDate, toDate, classFilter, annotationFilter])

  function applySearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setOffset(0); setSearch(searchInput.trim())
    if (search === searchInput.trim()) refresh()
  }
  function cancelUpload() {
    uploadControl.current?.abort()
  }

  async function uploadFiles(files: FileList | null) {
    if (!files?.length || !projectId || uploading || uploadControl.current) return
    const control = new AbortController()
    uploadControl.current = control
    let timedOut = false
    const timer = window.setTimeout(() => {
      timedOut = true
      control.abort()
    }, TRANSFER_TIMEOUT_MS)
    setUploading(true); setError(''); setNotice(''); setUploadReport([])
    try {
      const result = await uploadAssets(token, projectId, Array.from(files), control.signal)
      if (control.signal.aborted) return
      if ('items' in result) {
        const batch = result as BatchUploadResponse
        setNotice(`Загружено: ${batch.success} · Ошибок: ${batch.failed}`)
        setUploadReport(batch.items.map(item => item.error
          ? `${item.filename}: ${item.error.message} (${item.error.code})`
          : `${item.filename}: ${item.status === 'already_linked' ? 'уже в проекте' : 'сохранено'}`))
      } else {
        setNotice(result.link_created ? 'Изображение сохранено в проекте' : 'Изображение уже привязано к проекту')
      }
      setOffset(0); refresh()
    } catch (err) {
      if (control.signal.aborted) {
        setNotice(timedOut ? 'Превышено время передачи. Проверьте каталог: сервер мог сохранить файл.' : CANCELLATION_NOTE)
        setOffset(0); refresh()
      } else {
        setError(message(err))
      }
    } finally {
      window.clearTimeout(timer)
      if (uploadControl.current === control) {
        uploadControl.current = null
        setUploading(false)
      }
    }
  }

  return <div className="gallery-view">
    <div className="page-heading">
      <div className="eyebrow">ЭТАП 3 · ХРАНИЛИЩЕ ИЗОБРАЖЕНИЙ</div>
      <h1>Галерея изображений</h1>
      <p>Исходные файлы сохраняются без изменений. Превью, поиск и списки загружаются через выбранный REST-профиль.</p>
    </div>
    {!token ? <div className="empty-state"><h2>Подключитесь к API</h2><p>Токен требуется для просмотра и загрузки изображений.</p></div> :
      <section className="panel gallery-panel">
        <div className="gallery-toolbar">
          <label>Проект
            <select aria-label="Проект галереи" value={projectId} onChange={event => {
              setProjectId(event.target.value); setOffset(0); setSelected(null); setClassFilter(''); setAnnotationFilter(''); setClasses([])
            }}>
              <option value="">Все изображения</option>
              {projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
          </label>
          <div className="gallery-toolbar-actions">
            <button className="button subtle" onClick={refresh} disabled={loading} aria-label="Обновить галерею">
              <RefreshCw size={16}/> Обновить
            </button>
            <label className={`button primary gallery-upload ${!projectId || uploading ? 'disabled' : ''}`}>
              {uploading ? <LoaderCircle size={17} className="spin"/> : <Upload size={17}/>}
              {uploading ? 'Загрузка…' : 'Загрузить изображения'}
              <input aria-label="Файлы для загрузки" type="file" accept={IMAGE_TYPES} multiple
                disabled={!projectId || uploading} onChange={event => {
                  void uploadFiles(event.target.files)
                  event.target.value = ''
                }} />
            </label>
            {uploading && <button type="button" className="button subtle"
              aria-label="Отменить загрузку" onClick={cancelUpload}>
              <X size={16}/> Отменить загрузку
            </button>}
          </div>
        </div>
        {!projectId && <div className="gallery-tip">Для загрузки сначала выберите проект. Просматривать можно и общий каталог.</div>}
        <form className="gallery-filters" onSubmit={applySearch}>
          <label className="catalog-search">
            <Search size={17}/>
            <input aria-label="Поиск изображений" value={searchInput} maxLength={200}
              onChange={event => setSearchInput(event.target.value)} placeholder="Имя исходного файла или имя в проекте"/>
          </label>
          <button type="submit" className="button subtle">Найти</button>
          <select aria-label="Формат изображений" value={mime} onChange={event => { setMime(event.target.value); setOffset(0) }}>
            {MIME_OPTIONS.map(item => <option key={item.value} value={item.value}>{item.text}</option>)}
          </select>
          <label>Дата с (UTC) <input type="date" aria-label="Дата с (UTC)" value={fromDate}
            onChange={event => { setFromDate(event.target.value); setOffset(0) }}/></label>
          <label>Дата по (UTC) <input type="date" aria-label="Дата по (UTC)" value={toDate}
            onChange={event => { setToDate(event.target.value); setOffset(0) }}/></label>
          <select aria-label="Сортировка изображений" value={sort} onChange={event => { setSort(event.target.value); setOffset(0) }}>
            <option value="-created_at">Сначала новые</option><option value="created_at">Сначала старые</option>
            <option value="original_filename">По имени ↑</option><option value="-original_filename">По имени ↓</option>
            <option value="-byte_size">По размеру ↓</option>
          </select>
        </form>
        {projectId && <div className="gallery-filters">
          <label>Разметка <select aria-label="Состояние разметки в галерее" value={annotationFilter} onChange={e => { setAnnotationFilter(e.target.value as typeof annotationFilter); setOffset(0) }}>
            <option value="">Все состояния</option>{Object.entries(annotationStates).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
          <label>Класс <select aria-label="Класс разметки в галерее" value={classFilter} onChange={e => { setClassFilter(e.target.value); setOffset(0) }}>
            <option value="">Все классы</option>{classes.map(c => <option key={c.id} value={c.id}>{c.name}{c.is_active ? '' : ' (архив)'}</option>)}
          </select></label>
          <button className="button subtle" onClick={() => { setClassFilter(''); setAnnotationFilter(''); setOffset(0) }}>Сбросить фильтры разметки</button>
        </div>}
        {error && <div className="alert" role="alert"><AlertCircle size={16}/>{error}</div>}
        {notice && <div className="catalog-notice" role="status">{notice}</div>}
        {uploadReport.length > 0 && <details className="gallery-upload-report">
          <summary>Результат загрузки по файлам</summary>
          <ul>{uploadReport.map((line, index) => <li key={index}>{line}</li>)}</ul>
        </details>}
        {loading && <div className="loading-line" role="status">Получение изображений…</div>}
        {!loading && page?.total === 0 && <div className="catalog-empty">Изображений нет. Загрузите файлы в выбранный проект или измените фильтры.</div>}
        {page && page.items.length > 0 && <div className="gallery-grid" aria-label="Список изображений">
          {page.items.map((item: AssetListItem) => <button
            key={item.asset.id} className="gallery-tile" onClick={() => setSelected(item.asset)}
            aria-label={`Просмотреть ${item.display_name || item.asset.original_filename}`}>
            <div className="gallery-thumb"><AssetPreview token={token} asset={item.asset}/></div>
            <div className="gallery-tile-info">
              <strong title={item.display_name || item.asset.original_filename}>{item.display_name || item.asset.original_filename}</strong>
              <small>{item.asset.width} × {item.asset.height} · {item.asset.bit_depth} бит</small>
              {item.annotation_summary && <small>Разметка: {annotationStates[item.annotation_summary.state]} · наборов {item.annotation_summary.set_count}</small>}
              <small>{fileSize(item.asset.byte_size)} · {item.asset.mime_type.replace('image/', '').toUpperCase()}</small>
            </div>
          </button>)}
        </div>}
        <div className="catalog-pagination gallery-pagination">
          <span>Всего: {page?.total ?? 0}</span>
          <div>
            <button className="button subtle" disabled={loading || offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
              <ChevronLeft size={16}/> Назад
            </button>
            <span>{Math.floor(offset / PAGE_SIZE) + 1} / {Math.max(1, Math.ceil((page?.total ?? 0) / PAGE_SIZE))}</span>
            <button className="button subtle" disabled={loading || !page || offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>
              Далее <ChevronRight size={16}/>
            </button>
          </div>
        </div>
      </section>}
    {token && selected && <Viewer key={selected.id} token={token} asset={selected} onClose={closeViewer} projects={projects} onChanged={refresh} onAnnotate={projectId && onAnnotate ? () => onAnnotate(projectId, selected) : undefined}/>}
  </div>
}
