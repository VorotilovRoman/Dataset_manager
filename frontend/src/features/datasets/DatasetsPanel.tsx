import { useEffect, useRef, useState, type RefObject } from 'react'
import { allProjects } from '../../shared/api/catalog'
import { listAssets } from '../../shared/api/assets'
import { listSets, listRevisions } from '../../shared/api/annotations'
import AssetPreview from '../../shared/components/AssetPreview'
import { ApiError } from '../../shared/api/client'
import * as api from '../../shared/api/datasets'
import { splits, type Dataset, type Version, type Item, type Split, type Stats, type Validation, type PublishCommand } from '../../shared/types/datasets'
import type { Project } from '../../shared/types/catalog'
import type { AssetPage } from '../../shared/types/assets'
import type { AnnotationSet, RevisionSummary } from '../../shared/types/annotations'
import './datasets.css'

type Props = { token: string; guard: RefObject<() => boolean> }
const pageSize = 20
const message = (error: unknown) => error instanceof Error ? error.message : String(error)
const button = 'button subtle'
export default function DatasetsPanel({ token, guard }: Props) {
  const [picked, setPicked] = useState<string[]>([])
  const [seriesName, setSeriesName] = useState('')
  const [projects, setProjects] = useState<Project[]>([])
  const [project, setProject] = useState('')
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [dataset, setDataset] = useState<Dataset | null>(null)
  const [versions, setVersions] = useState<Version[]>([])
  const [version, setVersion] = useState<Version | null>(null)
  const [items, setItems] = useState<Item[]>([])
  const [dirty, setDirty] = useState(false)
  const [archived, setArchived] = useState(false)
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const [needsRefresh, setNeedsRefresh] = useState(false)
  const [stats, setStats] = useState<Stats | null>(null)
  const [report, setReport] = useState<Validation | null>(null)
  const [allow, setAllow] = useState(false)
  const [pending, setPending] = useState<PublishCommand | null>(null)
  const [ratios, setRatios] = useState(['70', '20', '10'])
  const [seed, setSeed] = useState('42')
  const [gallery, setGallery] = useState<AssetPage | null>(null)
  const [query, setQuery] = useState('')
  const [activeQuery, setActiveQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [pinAsset, setPinAsset] = useState('')
  const [sets, setSets] = useState<AnnotationSet[]>([])
  const [setId, setSetId] = useState('')
  const [revisions, setRevisions] = useState<RevisionSummary[]>([])
  const [pin, setPin] = useState('')
  const lock = useRef(false)
  const read = useRef<AbortController | null>(null)
  const lifetime = useRef(0)
  const canEdit = !!dataset && version?.state === 'draft' && !dataset?.deleted_at && !needsRefresh && !pending
  const clean = !dirty && !busy && !needsRefresh && !pending
  const blocked = busy || !!pending
  const names = new Map(gallery?.items.map(x => [x.asset.id, x.display_name || x.asset.original_filename]))
  function canLeave() {
    if (lock.current || pending) return false
    return !dirty || window.confirm('Отменить несохранённые изменения состава?')
  }
  useEffect(() => { guard.current = canLeave; return () => { guard.current = () => true } })
  useEffect(() => {
    const generation = ++lifetime.current
    let active = true
    if (token) allProjects(token).then(rows => { if (active && generation === lifetime.current) setProjects(rows) })
      .catch(error => { if (active) setStatus(message(error)) })
    return () => { active = false; lifetime.current++; read.current?.abort() }
  }, [token])
  useEffect(() => {
    const handler = (event: BeforeUnloadEvent) => {
      if (dirty || pending || lock.current) { event.preventDefault(); event.returnValue = '' }
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [dirty, pending])
  async function run(task: (signal: AbortSignal) => Promise<void>, mutation = false) {
    if (lock.current) return
    lock.current = true; setBusy(true); setStatus('')
    const controller = new AbortController()
    read.current = mutation ? null : controller
    try { await task(controller.signal) }
    catch (error) {
      setStatus(controller.signal.aborted ? 'Чтение отменено' : message(error) + (mutation ? ' · Сверьте состояние на сервере перед новой записью.' : ''))
      if (!controller.signal.aborted && (mutation || error instanceof api.DatasetReadConflict || (error instanceof ApiError && error.status === 409))) {
        setNeedsRefresh(true); setReport(null)
      }
    } finally { read.current = null; lock.current = false; setBusy(false) }
  }
  function resetVersion() {
    setPicked([]); setSeriesName('')
    setVersion(null); setItems([]); setDirty(false); setReport(null); setStats(null); setPending(null)
    setAllow(false); setOffset(0); setPinAsset(''); setSets([]); setRevisions([]); setSetId(''); setPin('')
  }
  async function loadProject(p: string, include: boolean, signal: AbortSignal) {
    const rows = p ? await api.listDatasets(token, p, include, signal) : []
    const page = p ? await listAssets(token, { project_id: p, limit: pageSize, offset: 0 }, signal) : null
    signal.throwIfAborted()
    setProject(p); setArchived(include); setDatasets(rows); setDataset(null); setVersions([])
    setGallery(page); setQuery(''); setActiveQuery(''); setNeedsRefresh(false); resetVersion()
  }
  async function readVersion(v: Version, signal: AbortSignal) {
    const [rows, summary] = await Promise.all([api.readItems(token, v, signal), api.stats(token, v.id, signal)])
    if (summary.revision !== v.revision || summary.version_id !== v.id || summary.state !== v.state)
      throw new api.DatasetReadConflict('Версия изменилась при чтении статистики; обновите данные')
    signal.throwIfAborted()
    return { v, rows, summary }
  }
  function applyVersion({ v, rows, summary }: Awaited<ReturnType<typeof readVersion>>) {
    setPicked([]); setVersion(v); setItems(rows); setDirty(false); setReport(null); setStats(summary); setOffset(0)
    setPinAsset(''); setSetId(''); setSets([]); setRevisions([]); setPin('')
    setAllow(v.publication?.allow_unannotated ?? false)
    const s = v.split_provenance
    setRatios(s ? [String(s.train), String(s.val), String(s.test)] : ['70', '20', '10'])
    setSeed(s?.seed ?? '42')
  }
  async function selectDataset(id: string, signal: AbortSignal, preferred?: string) {
    const d = await api.getDataset(token, id, signal)
    const include = archived || !!d.deleted_at
    const [vv, dd] = await Promise.all([api.listVersions(token, id, signal), api.listDatasets(token, project, include, signal)])
    const selected = vv.find(v => v.id === preferred) ?? vv.find(v => v.state === 'draft') ?? vv[0]
    const snapshot = selected ? await readVersion(await api.getVersion(token, selected.id, signal), signal) : null
    const confirmed = await api.getDataset(token, id, signal)
    if (confirmed.revision !== d.revision || (snapshot && snapshot.v.revision !== selected?.revision))
      throw new api.DatasetReadConflict('Датасет изменился при чтении; обновите данные')
    signal.throwIfAborted()
    if (snapshot) applyVersion(snapshot)
    else resetVersion()
    setDataset(confirmed); setVersions(vv); setDatasets(dd); setArchived(include); setNeedsRefresh(false)
  }
  function changeItem(id: string, patch: Partial<Pick<Item, 'split' | 'annotation_revision_id'>>) {
    setItems(old => old.map(i => i.asset_id === id ? { ...i, ...patch } : i))
    setDirty(true); setReport(null)
  }
  async function addMany(signal: AbortSignal, all: boolean) {
    const ids = new Set(all ? [] : picked)
    if (all) {
      let total: number | undefined
      do {
        const result = await listAssets(token,{project_id:project,limit:100,offset:ids.size},signal)
        total ??= result.total
        if (total > 10000) throw Error('Лимит версии — 10 000 снимков. Выберите часть проекта.')
        const before = ids.size
        result.items.forEach(row => ids.add(row.asset.id))
        if (total !== result.total || ids.size !== before + result.items.length || ids.size > total || (before === ids.size && total > before))
          throw Error('Состав проекта изменился. Повторите загрузку.')
      } while (ids.size < total)
    }
    if (signal.aborted) return
    items.forEach(i => ids.delete(i.asset_id))
    if (ids.size + items.length > 10000) throw Error('Лимит версии — 10 000 снимков.')
    if (ids.size) {
      setItems([...items, ...Array.from(ids, (asset_id): Item => ({asset_id, annotation_revision_id:null, split:'unassigned'}))])
      setDirty(true); setReport(null)
    }
    setPicked([]); setStatus('Добавлено снимков: ' + ids.size + '. Для YOLO закрепите ревизии и сохраните состав.')
  }
  async function pinMissing(signal: AbortSignal) {
    const updated = [...items]
    let count = 0, missing = 0
    for (const [index, item] of items.entries()) {
      if (item.annotation_revision_id) continue
      setStatus(`Проверка разметки · ${index+1} / ${items.length}`)
      const rows = (await listSets(token,project,item.asset_id,signal)).filter(s => s.latest_revision_id && s.task_kind !== 'classification'
        && (!seriesName.trim() || s.name === seriesName.trim()))
      if (signal.aborted) return
      if (rows.length !== 1) { missing++; continue }
      updated[index] = {...item, annotation_revision_id: rows[0].latest_revision_id}
      count++
    }
    if (count) { setItems(updated); setDirty(true); setReport(null) }
    setStatus(`Закреплено: ${count}. Без ревизии: ${missing}. Уточните имя серии при нескольких наборах. Сохраните состав.`)
  }
  function add(id: string) {
    setPicked(old => old.filter(value => value !== id))
    setItems(old => old.some(i => i.asset_id === id) ? old : [...old, { asset_id: id, annotation_revision_id: null, split: 'unassigned' }])
    setDirty(true); setReport(null)
  }
  async function openPin(id: string, signal: AbortSignal) {
    const available = await listSets(token, project, id, signal)
    signal.throwIfAborted()
    setPinAsset(id); setSets(available); setSetId(''); setRevisions([]); setPin('')
  }
  async function openSet(id: string, signal: AbortSignal) {
    const rr = id ? await listRevisions(token, id, signal) : []
    signal.throwIfAborted()
    setSetId(id); setRevisions(rr); setPin('')
  }
  function editMetadata(create: boolean) {
    if (!create && !dataset) return
    const name = window.prompt('Имя датасета', create ? '' : dataset!.name)
    if (name === null) return
    const description = window.prompt('Описание датасета', create ? '' : dataset!.description ?? '')
    if (description === null) return
    void run(async signal => {
      const d = create ? await api.createDataset(token, project, name, description || null)
        : await api.editDataset(token, dataset!, name, description || null)
      await selectDataset(d.id, signal, create ? undefined : version?.id)
    }, true)
  }
  async function reconcilePublish(signal: AbortSignal, retry: boolean) {
    if (!version || !pending) return
    const v = retry ? await api.publish(token, version.id, pending) : await api.getVersion(token, version.id, signal)
    if (v.publication?.operation_id === pending.operation_id) {
      await selectDataset(v.dataset_id, signal, v.id); setPending(null); setStatus('Публикация подтверждена')
    } else if (v.state === 'draft' && v.revision === pending.expected_revision) {
      setStatus('Публикация не подтверждена. Повторите ту же операцию или отмените намерение.')
    } else {
      await selectDataset(v.dataset_id, signal, v.id); setPending(null); setStatus('Состояние изменено другой операцией; данные обновлены')
    }
  }
  return <div className="datasets-workspace">
    <div className="page-heading"><h1>Датасеты и версии</h1><p>Состав, закреплённая разметка, split и история публикаций.</p></div>
    {!token && <p>Подключитесь к API.</p>}
    <div role="status" aria-live="polite">{busy ? 'Выполняется запрос…' : status}</div>
    {busy && read.current && <button className={button} onClick={() => read.current?.abort()}>Отменить чтение</button>}
    <section className="dataset-card">
      <div className="dataset-controls">
        <label>Проект датасетов<select aria-label="Проект датасетов" disabled={blocked || !token} value={project} onChange={e => { if (canLeave()) void run(s => loadProject(e.target.value, archived, s)) }}><option value="">Выберите проект</option>{projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <label><input type="checkbox" checked={archived} disabled={blocked || !project} onChange={e => { if (canLeave()) void run(s => loadProject(project, e.target.checked, s)) }}/> Показать архивные</label>
        <label>Датасет<select aria-label="Датасет" value={dataset?.id ?? ''} disabled={blocked || !project} onChange={e => { const id = e.target.value; if (!canLeave()) return; if (id) void run(s => selectDataset(id, s)); else { setDataset(null); setVersions([]); resetVersion(); setNeedsRefresh(false) } }}><option value="">Выберите датасет</option>{datasets.map(d => <option key={d.id} value={d.id}>{d.name}{d.deleted_at ? ' (архив)' : ''}</option>)}</select></label>
        <button className={button} disabled={!project || !clean} onClick={() => editMetadata(true)}>Создать датасет</button>
        <button className={button} disabled={!dataset || !!dataset.deleted_at || !clean} onClick={() => editMetadata(false)}>Изменить датасет</button>
        <button className={button} disabled={!dataset || !!dataset.deleted_at || !clean} onClick={() => { if (dataset && window.confirm('Архивировать датасет? История сохранится.')) void run(async s => { await api.archiveDataset(token, dataset); await selectDataset(dataset.id, s, version?.id); }, true) }}>Архивировать</button>
        <button className={button} disabled={blocked || !project} onClick={() => { if (canLeave()) void run(s => dataset ? selectDataset(dataset.id, s, version?.id) : loadProject(project, archived, s)) }}>Обновить / отменить изменения</button>
      </div>
      {dataset && <><p>{dataset.description} · revision {dataset.revision}{dataset.deleted_at ? ' · архив' : ''}</p>
        <div className="dataset-controls"><label>Версия<select aria-label="Версия" value={version?.id ?? ''} disabled={blocked} onChange={e => { const id = e.target.value; if (id && canLeave()) void run(s => selectDataset(dataset.id, s, id)) }}><option value="">Нет версии</option>{versions.map(v => <option key={v.id} value={v.id}>v{v.version_no} · {v.state} · rev {v.revision}</option>)}</select></label>
          <button className={button} disabled={!clean || !!dataset.deleted_at || versions.some(v => v.state === 'draft')} onClick={() => void run(async s => { const d = await api.createDraft(token, dataset); await selectDataset(dataset.id, s, d.id) }, true)}>Создать черновик</button></div></>}
    </section>
    {needsRefresh && <p role="alert">Запись не подтверждена или конфликт. Сначала обновите состояние; локальные правки не отправляются автоматически.</p>}
    {version && <section className="dataset-card"><h2>Версия {version.version_no} · {version.state} · rev {version.revision}</h2>
      {version.publication && <p>Опубликовано: {version.published_at} · SHA-256: <code>{version.publication.content_sha256}</code> · allow_unannotated: {String(version.publication.allow_unannotated)}</p>}
      {pending && <div className="dataset-controls"><p>Операция публикации {pending.operation_id}</p><button className={button} disabled={busy} onClick={() => void run(s => reconcilePublish(s, false))}>Сверить публикацию</button><button className={button} disabled={busy} onClick={() => void run(s => reconcilePublish(s, true), true)}>Повторить публикацию</button><button className={button} disabled={busy} onClick={() => { if (window.confirm('Отменить намерение? Серверная публикация не отменяется.')) void run(async s => { await selectDataset(version.dataset_id, s, version.id); setPending(null) }) }}>Обновить и отменить намерение</button></div>}
      {canEdit && <><h3>Галерея проекта</h3><div className="dataset-controls"><label>Поиск изображения<input value={query} disabled={busy} onChange={e => setQuery(e.target.value)}/></label><button className={button} disabled={busy} onClick={() => void run(async s => { const g = await listAssets(token, { project_id: project, q: query, limit: pageSize, offset: 0 }, s); s.throwIfAborted(); setGallery(g); setActiveQuery(query) })}>Найти</button></div>
        <div className="dataset-controls">
          <button className={button} disabled={busy || !picked.length} onClick={() => run(s => addMany(s,false))}>Добавить выбранные ({picked.length})</button>
          <button className={button} disabled={busy} onClick={() => run(s => addMany(s,true))}>Добавить весь проект</button>
          <button className={button} disabled={busy || !picked.length} onClick={() => setPicked([])}>Снять отметки</button>
          <label>Имя серии (необязательно)<input disabled={busy} value={seriesName} onChange={e => setSeriesName(e.target.value)}/></label>
          <button className={button} disabled={busy || !items.some(i => !i.annotation_revision_id)} onClick={() => run(pinMissing)}>Закрепить разметку YOLO</button>
        </div>
        <small>Весь проект включает снимки вне поиска. Закрепляется последняя сохранённая ревизия единственного подходящего набора детекции или смешанного типа. Затем сохраните состав.</small>
        <ul className="dataset-gallery">{gallery?.items.map(g => <li key={g.asset.id}>
          <input type="checkbox" aria-label={'Выбрать ' + g.asset.original_filename} disabled={busy || items.some(i => i.asset_id === g.asset.id)}
            checked={picked.includes(g.asset.id)} onChange={e => setPicked(e.target.checked ? [...picked,g.asset.id] : picked.filter(id => id !== g.asset.id))}/>
          <div className="dataset-thumb"><AssetPreview token={token} asset={g.asset}/></div><span>{g.display_name || g.asset.original_filename}<small>{g.asset.width} × {g.asset.height} · {g.asset.mime_type}</small></span><button className={button} disabled={busy || items.some(i => i.asset_id === g.asset.id)} onClick={() => add(g.asset.id)}>Добавить {g.asset.original_filename}</button></li>)}</ul>
        {gallery && <div className="dataset-controls"><span>{gallery.items.length ? gallery.offset + 1 : 0}–{gallery.offset + gallery.items.length} / {gallery.total}</span>{[-1, 1].map(dir => <button key={dir} className={button} disabled={busy || (dir < 0 ? gallery.offset === 0 : gallery.offset + pageSize >= gallery.total)} onClick={() => void run(async s => { const g = await listAssets(token, { project_id: project, q: activeQuery, limit: pageSize, offset: Math.max(0, gallery.offset + dir * pageSize) }, s); s.throwIfAborted(); setGallery(g) })}>{dir < 0 ? 'Предыдущие изображения' : 'Следующие изображения'}</button>)}</div>}</>}
      <h3>Состав ({items.length}) {dirty && '· не сохранён'}</h3>
      <div className="dataset-table"><table><thead><tr><th>Изображение</th><th>Закреплённая ревизия</th><th>Split</th><th>Действия</th></tr></thead><tbody>{items.slice(offset, offset + pageSize).map(i => <tr key={i.asset_id}><td>{names.get(i.asset_id) || i.asset_id}</td><td>{i.annotation_revision_id ?? 'null — без разметки'}</td><td><select aria-label={'Split ' + i.asset_id} value={i.split} disabled={!canEdit || busy} onChange={e => changeItem(i.asset_id, { split: e.target.value as Split })}>{splits.map(s => <option key={s}>{s}</option>)}</select></td><td>{canEdit && <><button className={button} disabled={busy} onClick={() => void run(s => openPin(i.asset_id, s))}>Выбрать ревизию</button><button className={button} disabled={busy} onClick={() => { setItems(old => old.filter(x => x.asset_id !== i.asset_id)); setOffset(0); setDirty(true); setReport(null); setPinAsset('') }}>Исключить</button></>}</td></tr>)}</tbody></table></div>
      <div className="dataset-controls"><button className={button} disabled={busy || offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>Предыдущие элементы</button><button className={button} disabled={busy || offset + pageSize >= items.length} onClick={() => setOffset(offset + pageSize)}>Следующие элементы</button></div>
      {canEdit && pinAsset && <div className="dataset-controls"><p>Разметка изображения {pinAsset}</p><label>Набор аннотаций<select aria-label="Набор аннотаций" disabled={busy} value={setId} onChange={e => { const id = e.target.value; void run(s => openSet(id, s)) }}><option value="">Выберите набор</option>{sets.map(s => <option key={s.id} value={s.id}>{s.name} · {s.task_kind}</option>)}</select></label><label>Историческая ревизия<select aria-label="Историческая ревизия" disabled={busy} value={pin} onChange={e => setPin(e.target.value)}><option value="">Выберите ревизию или null</option><option value="__null__">null — без разметки</option>{revisions.map(r => <option key={r.id} value={r.id}>Ревизия {r.revision_no} · {r.image_label_count} labels / {r.object_count} objects</option>)}</select></label><button className={button} disabled={busy || !pin} onClick={() => { changeItem(pinAsset, { annotation_revision_id: pin === '__null__' ? null : pin }); setPinAsset('') }}>Закрепить выбранное</button><button className={button} disabled={busy} onClick={() => setPinAsset('')}>Отменить выбор</button></div>}
      {canEdit && <><button className="button primary" disabled={busy || !dirty} onClick={() => void run(async s => { const saved = await api.saveItems(token, version, items); await selectDataset(saved.dataset_id, s, saved.id) }, true)}>Сохранить состав</button>
        <h3>Автоматическое разбиение</h3><div className="dataset-controls">{['Train %', 'Val %', 'Test %'].map((label, idx) => <label key={label}>{label}<input type="number" min="0" max="100" step="1" disabled={!clean} value={ratios[idx]} onChange={e => setRatios(old => old.map((x, i) => i === idx ? e.target.value : x))}/></label>)}<label>Seed (int64)<input value={seed} disabled={!clean} onChange={e => setSeed(e.target.value)}/></label><button className={button} disabled={!clean} onClick={() => { if (ratios.some(x => !/^\d+$/.test(x))) { setStatus('Введите целые проценты'); return } const [train,val,test] = ratios.map(Number); void run(async s => { const saved = await api.autoSplit(token, version, { train,val,test,seed }); await selectDataset(saved.dataset_id, s, saved.id) }, true) }}>Авто split</button></div>
        <h3>Проверка и публикация</h3><div className="dataset-controls"><label><input type="checkbox" checked={allow} disabled={!clean} onChange={e => { setAllow(e.target.checked); setReport(null) }}/> Разрешить неразмеченные (allow_unannotated)</label><button className={button} disabled={!clean} onClick={() => void run(async s => { const v = await api.validate(token, version, allow, s); if (v.revision !== version.revision || v.version_id !== version.id || v.allow_unannotated !== allow) throw new Error('Устаревший отчёт'); s.throwIfAborted(); setReport(v) })}>Валидировать</button>
          <button className="button primary" disabled={!clean || !report?.valid} onClick={() => { if (!window.confirm('Опубликовать неизменяемую версию?')) return; const command = { expected_revision: version.revision, allow_unannotated: allow, operation_id: crypto.randomUUID() }; setPending(command); void run(async s => { const v = await api.publish(token, version.id, command); if (v.publication?.operation_id !== command.operation_id) throw new Error('Не совпадает operation_id'); await selectDataset(v.dataset_id, s, v.id); setPending(null); setStatus('Публикация подтверждена') }, true) }}>Опубликовать</button></div></>}
      {version.split_provenance && <p>Split: {version.split_provenance.algorithm} · {version.split_provenance.train}/{version.split_provenance.val}/{version.split_provenance.test} · seed {version.split_provenance.seed}</p>}
      {report && <div><h3>{report.valid ? 'Проверка пройдена' : 'Есть блокирующие ошибки'}</h3><p>Split: {splits.map(s => s + ': ' + report.split_counts[s]).join(' · ')}</p><p>Изображений: {report.total} · {Object.entries(report.annotation_counts).map(([k,v]) => k + ': ' + v).join(' · ')}</p><ul>{report.issues.map((i,n) => <li key={n}>{i.severity}: {i.code} {i.asset_id} {i.class_id} {i.split}</li>)}</ul></div>}
      {stats && <div><h3>Статистика сохранённой версии (rev {stats.revision})</h3>{dirty && <p>Не включает несохранённый состав.</p>}<div className="dataset-table"><table data-testid="dataset-stats"><thead><tr><th>Split</th><th>Изображения</th><th>Без разметки</th><th>Negative</th><th>Размечено</th><th>Labels</th><th>BBox</th><th>Байт</th></tr></thead><tbody>{(['Всего', ...splits] as const).map(s => { const t = s === 'Всего' ? stats.totals : stats.splits[s]; return <tr key={s}><td>{s}</td><td>{t.images}</td><td>{t.unstarted}</td><td>{t.empty}</td><td>{t.annotated}</td><td>{t.image_labels}</td><td>{t.bboxes}</td><td>{t.original_bytes}</td></tr> })}</tbody></table></div>
        <h3>Классы</h3><p>{version.state === 'draft' ? 'UUID исторических классов; конфликты метаданных отображаются при валидации.' : 'Имена из неизменяемого classes_snapshot.'}</p><div className="dataset-table"><table data-testid="dataset-class-stats"><thead><tr><th>Класс</th><th>Split</th><th>Изображения</th><th>Labels</th><th>BBox</th></tr></thead><tbody>{stats.classes.flatMap(c => (['Всего', ...splits] as const).map(s => { const t = s === 'Всего' ? c : c.splits[s]; const cls = version.classes_snapshot.find(x => x.id === c.class_id); return <tr key={c.class_id + s}><td>{cls ? cls.name + ' (' + cls.code + ')' : c.class_id}</td><td>{s}</td><td>{t.images}</td><td>{t.image_labels}</td><td>{t.bboxes}</td></tr> }))}</tbody></table></div></div>}
    </section>}
  </div>
}
