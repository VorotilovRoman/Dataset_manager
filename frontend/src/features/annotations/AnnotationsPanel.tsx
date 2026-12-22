import { useEffect, useRef, useState, type RefObject } from 'react'
import { allProjects, listClasses } from '../../shared/api/catalog'
import { assetBinary, listAssets } from '../../shared/api/assets'
import { ApiError } from '../../shared/api/client'
import { createSet, getSet, getRevision, listSets, listRevisions, saveRevision } from '../../shared/api/annotations'
import type { Asset, AssetPage } from '../../shared/types/assets'
import type { CatalogClass, Project } from '../../shared/types/catalog'
import type { AnnotationSet, AnnotationState, Box, Geometry, ImageLabel, Revision, RevisionSummary, SaveRevision, TaskKind } from '../../shared/types/annotations'
import AnnotationCanvas from './AnnotationCanvas'
import { validGeometry } from './geometry'
import './annotations.css'

interface Props { token: string; initial: { projectId: string; asset: Asset } | null; guard: RefObject<() => boolean> }
const states = { unstarted: 'Не начата', empty: 'Пустая', annotated: 'Размечено' }
const errorText = (err: unknown) => err instanceof Error ? err.message : String(err)
const PAGE = 20

export default function AnnotationsPanel({ token, initial, guard }: Props) {
  const [projects, setProjects] = useState<Project[]>([])
  type Step = { asset: Asset, sid: string }
  const [picked, setPicked] = useState<Asset[]>([])
  const [queue, setQueue] = useState<Step[]>([])
  const [pid, setPid] = useState(initial?.projectId || '')
  const [asset, setAsset] = useState<Asset | null>(initial?.asset || null)
  const [classes, setClasses] = useState<CatalogClass[]>([])
  const [classId, setClassId] = useState('')
  const [filter, setFilter] = useState<AnnotationState | ''>('')
  const [classFilter, setClassFilter] = useState('')
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<AssetPage | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [sets, setSets] = useState<AnnotationSet[]>([])
  const [sid, setSid] = useState('')
  const [current, setCurrent] = useState<AnnotationSet | null>(null)
  const [history, setHistory] = useState<RevisionSummary[]>([])
  const [loaded, setLoaded] = useState<Revision | null>(null)
  const [base, setBase] = useState<string | null>(null)
  const [labels, setLabels] = useState<ImageLabel[]>([])
  const [boxes, setBoxes] = useState<Box[]>([])
  const [selected, setSelected] = useState('')
  const [dirty, setDirty] = useState(false)
  const [historical, setHistorical] = useState(false)
  const [busy, setBusy] = useState(false)
  const [ready, setReady] = useState(false)
  const [pending, setPending] = useState<SaveRevision | null>(null)
  const [notice, setNotice] = useState('')
  const [url, setUrl] = useState('')
  const [name, setName] = useState('')
  const [kind, setKind] = useState<TaskKind>('mixed')
  const [showBoxes, setShowBoxes] = useState(true)
  const [showNames, setShowNames] = useState(true)
  const mutation = useRef(false)
  const live = useRef(true)
  const pendingRef = useRef<SaveRevision | null>(null)
  const dirtyRef = useRef(false)
  function mark(value: boolean) { dirtyRef.current = value; setDirty(value) }
  function setUncertain(value: SaveRevision | null) { pendingRef.current = value; setPending(value) }
  function mayLeave() {
    if (mutation.current) return false
    if (pendingRef.current) return window.confirm('Результат сохранения не определён. Покинуть разметку без сверки?')
    return !dirtyRef.current || window.confirm('Отбросить несохранённые изменения?')
  }
  useEffect(() => {
    live.current = true
    guard.current = mayLeave
    const before = (e: BeforeUnloadEvent) => { if (mutation.current || dirtyRef.current || pendingRef.current) { e.preventDefault(); e.returnValue = '' } }
    window.addEventListener('beforeunload', before)
    return () => { live.current = false; guard.current = () => true; window.removeEventListener('beforeunload', before) }
  }, [guard])
  useEffect(() => {
    if (!token) return
    let active = true
    allProjects(token).then(rows => { if (active) setProjects(rows) }).catch(err => { if (active) setNotice(errorText(err)) })
    return () => { active = false }
  }, [token])
  useEffect(() => {
    if (!pid || !token) { setClasses([]); return }
    let active = true
    async function fetchClasses() {
      const rows: CatalogClass[] = []
      for (;;) {
        const part = await listClasses(token, pid, { limit: 100, offset: rows.length, include_inactive: true })
        if (!active) return
        rows.push(...part.items)
        if (rows.length >= part.total) break
        if (!part.items.length) throw new Error('Неполный список классов')
      }
      setClasses(rows)
      setClassId(old => rows.some(c => c.id === old && c.is_active) ? old : rows.find(c => c.is_active && c.kind !== 'image')?.id || '')
    }
    fetchClasses().catch(err => { if (active) setNotice(errorText(err)) })
    return () => { active = false }
  }, [token, pid, refresh])
  useEffect(() => {
    setPage(null)
    if (!pid || !token) return
    const controller = new AbortController()
    listAssets(token, { project_id: pid, limit: PAGE, offset, q: search, class_id: classFilter || undefined,
      annotation_state: filter || undefined, include_annotation_summary: true }, controller.signal)
      .then(data => { if (!controller.signal.aborted) setPage(data) })
      .catch(err => { if (!controller.signal.aborted) setNotice(errorText(err)) })
    return () => controller.abort()
  }, [token, pid, offset, search, filter, classFilter, refresh])
  useEffect(() => {
    setUrl('')
    if (!asset || !token) return
    const controller = new AbortController()
    let objectUrl = ''
    assetBinary(token, asset.id, 'display', controller.signal).then(async blob => {
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      const image = new Image(); image.src = objectUrl; await image.decode()
      if (controller.signal.aborted) return
      if (image.naturalWidth !== asset.width || image.naturalHeight !== asset.height) throw new Error('Размер изображения не совпадает с оригиналом')
      setUrl(objectUrl)
    }).catch(err => { if (!controller.signal.aborted) setNotice(errorText(err)) })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [token, asset])
  useEffect(() => {
    setSets([])
    if (!asset || !pid || !token) return
    const controller = new AbortController()
    listSets(token, pid, asset.id, controller.signal).then(rows => {
      if (!controller.signal.aborted) { setSets(rows); setSid(old => rows.some(s => s.id === old) ? old : rows[0]?.id || '') }
    }).catch(err => { if (!controller.signal.aborted) setNotice(errorText(err)) })
    return () => controller.abort()
  }, [token, pid, asset, refresh])
  function apply(rev: Revision | null, set: AnnotationSet) {
    setCurrent(set); setLoaded(rev); setBase(set.latest_revision_id)
    setLabels(rev?.image_labels || []); setBoxes(rev?.objects || []); setSelected('')
    setHistorical(!!rev && rev.id !== set.latest_revision_id); mark(false); setUncertain(null); setReady(true)
  }
  useEffect(() => {
    setReady(false); setCurrent(null); setHistory([])
    if (!sid || !token) return
    const controller = new AbortController()
    async function load() {
      const set = await getSet(token, sid, controller.signal)
      const rows = await listRevisions(token, sid, controller.signal)
      const rev = set.latest_revision_id ? await getRevision(token, set.latest_revision_id, controller.signal) : null
      if (!controller.signal.aborted) { setHistory(rows); apply(rev, set) }
    }
    load().catch(err => { if (!controller.signal.aborted) setNotice(errorText(err)) })
    return () => controller.abort()
  }, [token, sid, refresh])
  function resetSelection() {
    setReady(false); setSid(''); setCurrent(null); setLoaded(null); setLabels([]); setBoxes([]); setSelected('')
    mark(false); setUncertain(null); setHistorical(false)
  }
  function changeAsset(next: Asset | null) {
    if (!mayLeave()) return
    resetSelection(); setAsset(next); setNotice('')
  }
  function changeProject(next: string) {
    if (!mayLeave()) return
    setPicked([]); setQueue([]); resetSelection(); setAsset(null); setPid(next); setClasses([]); setClassFilter(''); setOffset(0); setNotice('')
  }
  function changeSet(next: string) {
    if (!mayLeave()) return
    resetSelection(); setSid(next); setNotice('')
  }
  async function execute(operation: () => Promise<void>) {
    if (mutation.current) return
    mutation.current = true; setBusy(true); setNotice('')
    try { await operation() } catch (err) { if (live.current) setNotice(errorText(err)) }
    finally { mutation.current = false; if (live.current) setBusy(false) }
  }
  const position = queue.findIndex(step => step.sid === sid)
  function openStep(step: Step) {
    resetSelection(); setAsset(step.asset); setSid(step.sid); setRefresh(n => n + 1)
  }
  async function series() {
    if (!picked.length || !name.trim() || !mayLeave()) return
    await execute(async () => {
      const steps: Step[] = []
      for (const image of picked) {
        if (!live.current) return
        setNotice(`Серия · ${steps.length + 1} / ${picked.length}`)
        const matches = (await listSets(token, pid, image.id)).filter(s => s.name === name.trim() && s.task_kind === kind)
        if (!live.current) return
        if (matches.length > 1) throw new Error('Несколько одноимённых наборов. Укажите другое имя.')
        const row = matches[0] ?? await createSet(token, pid, image.id, name.trim(), kind)
        steps.push({ asset: image, sid: row.id })
      }
      if (live.current) { setQueue(steps); openStep(steps[0]); setNotice('Сохраняйте ревизию перед переходом к следующему снимку.') }
    })
  }
  async function addSet() {
    if (!asset || !pid || !name.trim() || !mayLeave()) return
    await execute(async () => {
      const set = await createSet(token, pid, asset.id, name, kind)
      if (live.current) { resetSelection(); setSets(rows => [...rows, set]); setSid(set.id); setName(''); setRefresh(n => n + 1) }
    })
  }
  async function chooseRevision(rid: string) {
    if (!sid || !mayLeave()) return
    await execute(async () => {
      const set = await getSet(token, sid)
      const rev = rid ? await getRevision(token, rid) : null
      if (live.current) apply(rev, set)
    })
  }
  const active = classes.filter(c => c.is_active)
  const labelClasses = active.filter(c => c.kind !== 'object')
  const objectClasses = active.filter(c => c.kind !== 'image')
  const editable = !!current?.is_editable && ready && !historical && !busy && !pending && !!url
  const box = boxes.find(b => b.id === selected)
  const compatible = labels.every(l => labelClasses.some(c => c.id === l.class_id)) &&
    boxes.every(b => objectClasses.some(c => c.id === b.class_id) && !!asset && validGeometry(b.geometry, asset.width, asset.height))
  const colors: Record<string, { name: string; color_hex: string }> = Object.fromEntries(
    [...(loaded?.classes_snapshot || []), ...(historical ? [] : classes)].map(c => [c.id, c]))
  function updateBox(id: string, g: Geometry) { setBoxes(rows => rows.map(b => b.id === id ? { ...b, geometry: g } : b)); mark(true) }
  function removeBox() { setBoxes(rows => rows.filter(b => b.id !== selected)); setSelected(''); mark(true) }
  async function commit() {
    if (!current || !ready || historical || !current.is_editable || (!pending && (!editable || !compatible || !url))) return
    const command = pending || { base_revision_id: base, operation_id: crypto.randomUUID(), image_labels: labels, objects: boxes }
    setUncertain(command)
    await execute(async () => {
      try {
        const rev = await saveRevision(token, current.id, command)
        if (!live.current) return
        setUncertain(null); mark(false); setNotice('Ревизия сохранена: ' + rev.revision_no)
        setRefresh(n => n + 1)
      } catch (err) {
        if (err instanceof ApiError && err.status >= 400 && err.status < 500) setUncertain(null)
        throw new Error(errorText(err) + (pendingRef.current ? ' — результат неизвестен; повторите ту же операцию.' : ' — черновик сохранён в редакторе.'))
      }
    })
  }
  async function reconcile() {
    const command = pendingRef.current
    if (!sid || !command) return
    await execute(async () => {
      const rows = await listRevisions(token, sid)
      const match = rows.find(row => row.operation_id === command.operation_id)
      if (!match) { setNotice('Операция пока не найдена. Повторите ту же операцию или проверьте доступность хранилища.'); return }
      const saved = await getRevision(token, match.id)
      const labelsMatch = saved.image_labels.length === command.image_labels.length &&
        saved.image_labels.every(l => command.image_labels.some(c => c.class_id === l.class_id))
      const boxesMatch = saved.objects.length === command.objects.length && saved.objects.every(b => command.objects.some(c =>
        c.id === b.id && c.class_id === b.class_id && c.kind === b.kind &&
        c.geometry.x === b.geometry.x && c.geometry.y === b.geometry.y &&
        c.geometry.width === b.geometry.width && c.geometry.height === b.geometry.height))
      if (saved.parent_revision_id !== command.base_revision_id || !labelsMatch || !boxesMatch) {
        setNotice('Найден operation_id с другим содержимым. Автоматическое подтверждение запрещено.'); return
      }
      if (live.current) {
        setUncertain(null); mark(false); setNotice('Сохранение подтверждено: ревизия ' + saved.revision_no)
        setRefresh(n => n + 1)
      }
    })
  }
  async function copyAgainstLatest() {
    if (!sid || pending || !window.confirm('Использовать текущий черновик как новую ревизию поверх актуальной?')) return
    await execute(async () => {
      const set = await getSet(token, sid)
      const rows = await listRevisions(token, sid)
      if (live.current) { setCurrent(set); setBase(set.latest_revision_id); setHistory(rows); setHistorical(false); mark(true) }
    })
  }
  const disabled = busy || !!pending
  return <div className="annotation-page" onKeyDown={e => {
    if (e.key === 'Delete' && editable && selected && !(e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement)) removeBox()
  }}>
    <div className="page-heading"><h1>Аннотации</h1><p>Отметьте снимки, задайте имя и тип серии. Для каждого снимка откроется или создастся одноимённый набор со своей историей.</p></div>
    {!token ? <p>Подключитесь к backend</p> : <>
      <div className="annotation-toolbar">
        <select aria-label="Проект аннотаций" value={pid} disabled={disabled} onChange={e => changeProject(e.target.value)}>
          <option value="">Выберите проект</option>{projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <input aria-label="Поиск изображений для разметки" value={search} disabled={disabled} onChange={e => { setSearch(e.target.value); setOffset(0) }}/>
        <select aria-label="Состояние разметки" disabled={disabled} value={filter} onChange={e => { setFilter(e.target.value as AnnotationState | ''); setOffset(0) }}>
          <option value="">Все состояния</option>{Object.entries(states).map(([k,v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select aria-label="Фильтр класса разметки" disabled={disabled} value={classFilter} onChange={e => { setClassFilter(e.target.value); setOffset(0) }}>
          <option value="">Все классы</option>{classes.map(c => <option key={c.id} value={c.id}>{c.name}{c.is_active ? '' : ' (архив)'}</option>)}
        </select>
      </div>
      <div className="annotation-workspace">
        <aside className="annotation-side">
          <h3>Изображения</h3>
          <div className="annotation-toolbar">
            <button disabled={disabled} onClick={() => setPicked([...new Map([...picked, ...(page?.items.map(r => r.asset) || [])].map(a => [a.id,a])).values()])}>Вся страница</button>
            <button disabled={disabled} onClick={() => setPicked([])}>Снять отметки</button>
          </div>
          {page?.items.map(row => <div key={row.asset.id} style={{display:'flex'}}>
            <input type="checkbox" aria-label={'В серию ' + row.asset.original_filename} disabled={disabled} checked={picked.some(a => a.id === row.asset.id)}
              onChange={e => setPicked(e.target.checked ? [...picked,row.asset] : picked.filter(a => a.id !== row.asset.id))}/>
            <button className="annotation-choice" aria-pressed={asset?.id === row.asset.id} disabled={disabled} key={row.asset.id} onClick={() => changeAsset(row.asset)}>
            {row.display_name || row.asset.original_filename}<small>{row.annotation_summary && states[row.annotation_summary.state]}</small>
          </button></div>)}
          <div className="annotation-toolbar"><button disabled={disabled || offset === 0} onClick={() => setOffset(n => Math.max(0,n-PAGE))}>Назад</button>
            <span>{page?.total ?? 0}</span><button disabled={disabled || !page || offset+PAGE >= page.total} onClick={() => setOffset(n => n+PAGE)}>Далее</button></div>
          <h3>Наборы</h3>
          <select aria-label="Набор разметки" disabled={disabled || !sets.length} value={sid} onChange={e => changeSet(e.target.value)}>
            <option value="">Выберите набор</option>{sets.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <input aria-label="Имя набора" placeholder="Имя набора или серии" value={name} disabled={disabled} onChange={e => setName(e.target.value)} maxLength={200}/>
          <select aria-label="Тип набора" value={kind} disabled={disabled} onChange={e => setKind(e.target.value as TaskKind)}>
            <option value="mixed">Смешанный</option><option value="classification">Классификация</option><option value="detection">Детекция</option>
          </select>
          <button className="button subtle" disabled={disabled || !asset || !name.trim()} onClick={addSet}>Создать набор</button>
          <button className="button primary" disabled={disabled || !picked.length || !name.trim()} onClick={series}>Открыть серию ({picked.length})</button>
          {queue.length > 0 && <div className="annotation-toolbar">
            <button disabled={disabled || position <= 0} onClick={() => mayLeave() && openStep(queue[position-1])}>← Назад</button>
            {position+1} / {queue.length}
            <button disabled={disabled || position+1 >= queue.length} onClick={() => mayLeave() && openStep(queue[position+1])}>Далее →</button>
          </div>}
          <h3>Ревизии</h3>
          {history.map(rev => <button key={rev.id} className="annotation-choice" aria-pressed={loaded?.id === rev.id} disabled={disabled} onClick={() => chooseRevision(rev.id)}>Ревизия {rev.revision_no}{rev.id === current?.latest_revision_id ? ' · актуальная' : ''}</button>)}
        </aside>
        <section className="annotation-center">
          <h3>{asset?.original_filename || 'Выберите изображение'}</h3>
          {asset && url ? <AnnotationCanvas key={asset.id} url={url} width={asset.width} height={asset.height} boxes={boxes} selected={selected}
            colors={colors} editable={editable} canDraw={current?.task_kind !== 'classification' && objectClasses.some(c => c.id === classId)}
            showBoxes={showBoxes} showNames={showNames} onSelect={setSelected}
            onCreate={g => { const id = crypto.randomUUID(); setBoxes(rows => [...rows, { id, class_id: classId, kind: 'bbox', geometry: g }]); setSelected(id); mark(true) }}
            onChange={updateBox}/> : <p>Полноразмерное изображение не загружено</p>}
          <div className="annotation-toolbar"><label><input type="checkbox" checked={showBoxes} onChange={e => setShowBoxes(e.target.checked)}/> Рамки</label>
            <label><input type="checkbox" checked={showNames} onChange={e => setShowNames(e.target.checked)}/> Подписи</label></div>
        </section>
        <aside className="annotation-side">
          <h3>Метки изображения</h3>
          {current?.task_kind !== 'detection' && [...new Set([...labelClasses.map(c => c.id), ...labels.map(l => l.class_id)])].map(id =>
            <label key={id}><input type="checkbox" checked={labels.some(l => l.class_id === id)} disabled={!editable || (!labelClasses.some(c => c.id === id) && !labels.some(l => l.class_id === id))}
              onChange={e => { setLabels(rows => e.target.checked ? [...rows, { class_id: id }] : rows.filter(l => l.class_id !== id)); mark(true) }}/>
              {colors[id]?.name || id}{!labelClasses.some(c => c.id === id) && ' (неактивен)'}</label>)}
          <h3>Объекты</h3>
          <select aria-label="Класс нового объекта" value={classId} disabled={!editable} onChange={e => setClassId(e.target.value)}>
            <option value="">Выберите класс</option>{objectClasses.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          {boxes.map((b,i) => <button key={b.id} className="annotation-choice" aria-pressed={selected === b.id} onClick={() => setSelected(b.id)}>{i+1}. {colors[b.class_id]?.name || b.class_id}</button>)}
          {box && <>
            <select aria-label="Класс выбранного объекта" disabled={!editable} value={box.class_id} onChange={e => { setBoxes(rows => rows.map(b => b.id === box.id ? { ...b, class_id: e.target.value } : b)); mark(true) }}>
              {!objectClasses.some(c => c.id === box.class_id) && <option value={box.class_id}>Недоступный класс</option>}
              {objectClasses.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            {(['x','y','width','height'] as const).map(key => <label key={key}>{key}<input type="number" step="any" aria-label={key} disabled={!editable}
              value={Number.isFinite(box.geometry[key]) ? box.geometry[key] : ''} onChange={e => updateBox(box.id, { ...box.geometry, [key]: e.target.value === '' ? NaN : Number(e.target.value) })}/></label>)}
            <button disabled={!editable} onClick={removeBox}>Удалить объект</button>
          </>}
        </aside>
      </div>
      <div className="annotation-toolbar">
        <span>{historical ? 'Историческая ревизия · чтение' : dirty ? 'Несохранённые изменения' : 'Нет несохранённых изменений'}</span>
        <button className="button subtle" disabled={disabled || !current} onClick={copyAgainstLatest}>На основе актуальной ревизии</button>
        <button className="button subtle" disabled={disabled || !sid} onClick={() => { if (mayLeave()) { mark(false); setRefresh(n => n+1) } }}>Отменить / обновить</button>
        {pending && <button className="button subtle" disabled={busy} onClick={reconcile}>Сверить сохранение</button>}
        <button className="button primary" disabled={busy || !current?.is_editable || !ready || historical || (!pending && (!compatible || !url))}
          onClick={commit}>{pending ? 'Повторить ту же операцию' : 'Сохранить ревизию'}</button>
      </div>
      {!compatible && <p role="alert">Исправьте геометрию или несовместимые классы перед сохранением.</p>}
      {notice && <p role="status">{notice}</p>}
    </>}
  </div>
}
