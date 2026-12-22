import { useEffect, useRef, useState } from 'react'
import { allProjects } from '../../shared/api/catalog'
import { listDatasets, listVersions, getVersion } from '../../shared/api/datasets'
import { getStorageStatus } from '../../shared/api/client'
import * as api from '../../shared/api/jobs'
import type { Project, CatalogPage } from '../../shared/types/catalog'
import type { Dataset, Version } from '../../shared/types/datasets'
import './jobs.css'

const states = ['queued','running','completed','failed','cancelled']
const labels: Record<string,string> = { queued:'В очереди', running:'Выполняется', completed:'Завершено', failed:'Ошибка', cancelled:'Отменено' }
const exportErrors: Record<string,string> = {
  "JOB_NO_PINNED_ANNOTATIONS": "Нет закреплённых ревизий. В черновике нажмите «Закрепить разметку YOLO», сохраните состав и создайте новый экспорт.",
  "JOB_NO_DETECTION_ANNOTATIONS": "Закреплена только классификация. Выберите ревизии детекции или смешанного типа и создайте новый экспорт.",
  "JOB_NO_SUPPORTED_IMAGES": "Все снимки с разметкой детекции пропущены. Проверьте формат и ориентацию. Используйте однокадровые 8-битные PNG/JPEG без альфа-канала или разрешите конвертацию подходящих снимков.",
  "JOB_INVALID_INPUT": "Проверьте версию, закреплённые ревизии, классы и форматы изображений. После исправлений создайте новое задание."
}
const kind = (j: api.Job) => j.kind === 'integrity_check' ? 'Диагностика' : 'YOLO Detect'
const message = (e: unknown) => e instanceof Error ? e.message : 'Ошибка API'
type Detail = api.IssuePage | api.ExportSummary

export default function JobsPanel({ token, active }: {token: string; active: boolean}) {
  const [projects, setProjects] = useState<Project[]>([])
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [versions, setVersions] = useState<Version[]>([])
  const [pid, setPid] = useState('')
  const [did, setDid] = useState('')
  const [vid, setVid] = useState('')
  const [version, setVersion] = useState<Version|null>(null)
  const [archived, setArchived] = useState(false)
  const [draft, setDraft] = useState(false)
  const [format, setFormat] = useState<'skip' | 'png' | 'jpeg'>('skip')
  const [nulls, setNulls] = useState(false)
  const [page, setPage] = useState<CatalogPage<api.Job>|null>(null)
  const [filter, setFilter] = useState('')
  const [selected, setSelected] = useState<api.Job|null>(null)
  const [detail, setDetail] = useState<Detail|null>(null)
  const [severity, setSeverity] = useState('')
  const [pending, setPending] = useState<api.Admission|null>(null)
  const [provider, setProvider] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const current = useRef<AbortController|null>(null)
  const alive = useRef(true)
  // One serial operation across polling, selection and actions. Unmount
  // aborts active HTTP; stale callbacks cannot publish a download.
  useEffect(() => { alive.current = true; return () => { alive.current = false; current.current?.abort() } }, [])
  async function work(fn: (signal: AbortSignal) => Promise<void>, quiet = false, timeout = 120000) {
    if (current.current || !alive.current) return
    const control = new AbortController(); current.current = control
    const timer = window.setTimeout(() => { if (alive.current && !control.signal.aborted) { setError('Превышено время запроса; проверьте историю перед повтором'); control.abort() } }, timeout)
    setBusy(true); if (!quiet) { setError(''); setNotice('') }
    try { await fn(control.signal) }
    catch (e) { if (alive.current && !control.signal.aborted) setError(message(e)) }
    finally {
      window.clearTimeout(timer)
      if (current.current === control) current.current = null
      if (alive.current) { setBusy(false); setDownloading(false) }
    }
  }
  function check(signal: AbortSignal) {
    if (signal.aborted || !alive.current) throw new DOMException('Отменено', 'AbortError')
  }
  async function refresh(signal: AbortSignal, offset = page?.offset || 0, state = filter, focus = selected?.id) {
    let p = await api.listJobs(token, offset, state, signal)
    if (offset && offset >= p.total) p = await api.listJobs(token, 0, state, signal)
    const j = focus ? await api.getJob(token, focus, signal) : null
    check(signal); setPage(p)
    if (j) {
      if (j.revision !== selected?.revision) setDetail(null)
      setSelected(j)
    }
  }
  async function catalog(signal: AbortSignal) {
    const [p, status] = await Promise.all([allProjects(token,signal), getStorageStatus(token,signal)])
    check(signal); setProjects(p); setProvider(status.provider + ' · ' + status.state)
  }
  useEffect(() => {
    if (!active || !token) return
    // Start only while visible; never submit or retry from the poller.
    const interval = window.setInterval(() => { if (!current.current) void work(s => refresh(s), true) }, 2500)
    return () => window.clearInterval(interval)
  }, [active, token, filter, selected?.id, selected?.revision, page?.offset])
  useEffect(() => {
    if (active && token) void work(async s => { await catalog(s); await refresh(s) })
    if (!active) current.current?.abort()
  }, [active, token])
  function projectChange(id: string, include = archived) {
    if (current.current) return
    setPid(id); setDid(''); setVid(''); setDatasets([]); setVersions([]); setVersion(null); setDraft(false); setNulls(false)
    if (id) void work(async s => { const rows = await listDatasets(token,id,include,s); check(s); setDatasets(rows) })
  }
  function datasetChange(id: string) {
    if (current.current) return
    setDid(id); setVid(''); setVersions([]); setVersion(null); setDraft(false); setNulls(false)
    if (id) void work(async s => {
      const rows = await listVersions(token,id,s)
      const pick = rows.filter(v => v.state === 'published').sort((a,b) => b.version_no-a.version_no)[0]
      const v = pick ? await getVersion(token,pick.id,s) : null
      check(s); setVersions(rows); setVid(v?.id || ''); setVersion(v)
    })
  }
  function versionChange(id: string) {
    if (current.current) return
    setVid(id); setVersion(null); setDraft(false); setNulls(false)
    if (id) void work(async s => { const v = await getVersion(token,id,s); check(s); setVersion(v) })
  }
  function submit(command: api.Admission) {
    if (current.current) return
    setPending(command)
    void work(async s => {
      const j = await api.admit(token,command,s); check(s)
      setPending(null); setSelected(j); setDetail(null); setNotice('Задание принято: ' + j.id)
      setFilter(''); await refresh(s,0,'',j.id)
    })
  }
  function action(j: api.Job, op: 'cancel'|'retry') {
    void work(async s => {
      try { const updated = await api.mutateJob(token,j,op,s); check(s); setSelected(updated); setDetail(null) }
      catch(e) {
        // Reconcile state after a stale CAS or a lost response, never repeat a mutation automatically.
        try { const fresh = await api.getJob(token,j.id,s); check(s); setSelected(fresh); setDetail(null) } catch { /* original error */ }
        throw e
      }
      await refresh(s,page?.offset || 0,filter,j.id)
    })
  }
  function readDetail(j: api.Job, offset = 0) {
    void work(async s => {
      const d = await (j.kind === 'integrity_check' ? api.issues(token,j.id,offset,s) : api.summary(token,j.id,offset,s))
      check(s); setDetail(d)
    })
  }
  function save(j: api.Job) {
    if (current.current) return
    setDownloading(true)
    void work(async s => {
      const blob = await api.download(token,j,s); check(s)
      const url = URL.createObjectURL(blob)
      try {
        const a = document.createElement('a')
        a.href=url; a.download=j.id + (j.kind === 'integrity_check' ? '.json' : '.zip')
        document.body.appendChild(a); a.click(); a.remove()
        setNotice('Размер и SHA-256 проверены. Файл передан браузеру.')
      } finally { window.setTimeout(() => URL.revokeObjectURL(url), 30000) }
    }, false, 300000)
  }
  const button = (label: string, fn: () => void, disabled = false) => <button className="button subtle" disabled={busy || disabled} onClick={fn}>{label}</button>
  if (!token) return <section className="empty-state"><h2>Подключитесь к backend</h2></section>
  return <div className="jobs-view">
    <div className="page-heading"><h1>Экспорт и задания</h1><p>Активное хранилище: {provider || '—'}. Резервное копирование, перенос и переключение выполняются только offline CLI.</p></div>
    {error && <div role="alert" className="alert">{error}</div>}
    {notice && <p role="status">{notice}</p>}
    <section className="panel"><h3>Экспорт YOLO Detect</h3>
      <div className="jobs-fields">
        <label>Проект экспорта<select value={pid} disabled={busy || !!pending} onChange={e=>projectChange(e.target.value)}><option value="">Выберите проект</option>{projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <label>Датасет экспорта<select value={did} disabled={busy || !!pending || !pid} onChange={e=>datasetChange(e.target.value)}><option value="">Выберите датасет</option>{datasets.map(d=><option key={d.id} value={d.id}>{d.name}{d.deleted_at?' (архив)':''}</option>)}</select></label>
        <label>Версия экспорта<select value={vid} disabled={busy || !!pending || !did} onChange={e=>versionChange(e.target.value)}><option value="">Выберите версию</option>{versions.map(v=><option key={v.id} value={v.id}>v{v.version_no} · {v.state} · rev {v.revision}</option>)}</select></label>
      </div>
      <label><input type="checkbox" checked={archived} disabled={busy || !!pending} onChange={e=>{setArchived(e.target.checked); projectChange(pid,e.target.checked)}}/> Архивные датасеты</label>
      {version && <p>Зафиксированная версия {version.id}, rev {version.revision}, {version.state}. Изменение версии требует нового чтения.</p>}
      <label><input type="checkbox" checked={draft} disabled={busy || !!pending || version?.state !== 'draft'} onChange={e=>setDraft(e.target.checked)}/> Разрешить экспорт черновика (точная ревизия, без публикации)</label>
      <label><input type="checkbox" checked={nulls} disabled={busy || !!pending} onChange={e=>setNulls(e.target.checked)}/> Разрешить изображения без закреплённой разметки (пропускаются)</label>
      <label>Несовместимые изображения
        <select disabled={busy || !!pending} value={format} onChange={e=>setFormat(e.target.value as typeof format)}>
          <option value="skip">Пропустить с предупреждением</option>
          <option value="png">Преобразовать в PNG</option>
          <option value="jpeg">Преобразовать в JPEG (с потерями)</option>
        </select>
      </label>
      <p>Только для копий в ZIP. 16 бит → 8 бит, прозрачность заменяется белым фоном. Многостраничные снимки и нестандартная ориентация пропускаются.</p>
      <div className="jobs-actions">{button('Обновить каталог экспорта',()=>void work(catalog),!!pending)}{button('Обновить версию экспорта',()=>versionChange(vid),!!pending||!vid)}<button className="button primary" disabled={busy || !!pending || !version || (version.state==='draft'&&!draft)} onClick={()=>version && submit({key:crypto.randomUUID(),versionId:version.id,command:{expected_revision:version.revision,allow_draft:draft,allow_unannotated:nulls,unsupported_format:format}})}>Создать экспорт</button></div>
    </section>
    <section className="panel"><h3>Глубокая диагностика</h3><p>Создаёт отчёт проверки целостности. Завершённое задание не означает PASS отчёта.</p>
      {button('Запустить глубокую диагностику',()=>submit({key:crypto.randomUUID()}),!!pending)}
      {pending && <div className="jobs-pending"><p>Запрос не подтверждён. Повтор использует тот же ключ и исходную команду.</p><code>{pending.key}</code>
        <div className="jobs-actions">{button('Повторить тот же запрос',()=>submit(pending))}{button('Отказаться от повтора',()=>{if(window.confirm('Задание могло быть принято. Проверьте историю перед новым запросом.'))setPending(null)})}</div></div>}
    </section>
    <section className="panel"><h3>История заданий</h3>
      <div className="jobs-actions"><label>Состояние<select value={filter} disabled={busy} onChange={e=>{setFilter(e.target.value);void work(s=>refresh(s,0,e.target.value))}}><option value="">Все</option>{states.map(s=><option key={s} value={s}>{labels[s]}</option>)}</select></label>{button('Обновить задания',()=>void work(s=>refresh(s)))}</div>
      <div className="catalog-table-scroll"><table className="catalog-table"><thead><tr><th>Задание</th><th>Состояние</th><th>Прогресс</th><th>Попытка / rev</th><th></th></tr></thead><tbody>
        {page?.items.map(j=><tr key={j.id}><td>{kind(j)}<small>{j.id}</small></td><td>{labels[j.state]}{j.cancel_requested?' · отмена запрошена':''}<small>{j.error_code}</small></td><td>{Math.round(j.progress*100)}% ({j.done}/{j.total??'—'})</td><td>{j.attempt} / {j.revision}</td><td>{button('Открыть '+j.id,()=>void work(async s=>{const f=await api.getJob(token,j.id,s);check(s);setSelected(f);setDetail(null)}))}</td></tr>)}
      </tbody></table></div>
      <div className="jobs-actions">{button('Предыдущие задания',()=>void work(s=>refresh(s,Math.max(0,(page?.offset||0)-20))),!page?.offset)}<span>{page?.offset||0} / {page?.total||0}</span>{button('Следующие задания',()=>void work(s=>refresh(s,(page?.offset||0)+20)),!page || page.offset+page.items.length>=page.total)}</div>
    </section>
    {selected && <section className="panel" data-testid="selected-job" data-job-id={selected.id} data-state={selected.state}><h3>Выбранное задание</h3>{selected.kind === 'yolo_detect_export' && selected.error_code && exportErrors[selected.error_code] && <p role="alert">{exportErrors[selected.error_code]}</p>}<code>{selected.id}</code><p>{kind(selected)} · {labels[selected.state]} · rev {selected.revision} · попытка {selected.attempt}</p><progress max={1} value={selected.progress}/><p>{selected.done}/{selected.total??'—'} · {selected.error_code||'—'}{selected.cancel_requested?' · отмена запрошена':''}</p>
      <div className="jobs-actions">
        {button('Отменить задание',()=>action(selected,'cancel'),!['queued','running'].includes(selected.state)||selected.cancel_requested)}
        {button('Повторить задание',()=>action(selected,'retry'),selected.state!=='failed'||!selected.retryable)}
        {button('Скачать результат',()=>save(selected),selected.state!=='completed'||!selected.artifact)}
        {button(selected.kind==='integrity_check'?'Показать нарушения':'Сводка экспорта',()=>readDetail(selected),selected.state!=='completed'||!selected.artifact)}
        {downloading && <button className="button subtle" onClick={()=>current.current?.abort()}>Отменить скачивание</button>}
      </div>
      {selected.artifact && <p>Размер: {selected.artifact.byte_size} байт · SHA-256: <code>{selected.artifact.sha256}</code></p>}
      {detail && <div className="jobs-detail">
        {'status' in detail ? <><h3>Целостность: {detail.status.toUpperCase()}</h3><p>Всего нарушений: {detail.total}. Фильтр применяется к текущей странице.</p>
          <label>Важность<select value={severity} onChange={e=>setSeverity(e.target.value)}><option value="">Все</option><option value="error">error</option><option value="warning">warning</option></select></label>
          <table className="catalog-table"><tbody>{detail.items.filter(i=>!severity||i.severity===severity).map((i,k)=><tr key={k}><td>{i.severity}</td><td>{i.code}</td><td>{i.entity_type}</td><td>{i.entity_id||'—'}</td></tr>)}</tbody></table></> :
          <><h3>Сводка YOLO Detect</h3><p>Версия {detail.version_id} · rev {detail.revision}</p><p>Snapshot SHA-256: <code>{detail.snapshot_sha256}</code></p><p>Экспорт: {JSON.stringify(detail.exported_counts)} · Пропуски: {JSON.stringify(detail.skipped_counts)}</p><p>Предупреждения: {JSON.stringify(detail.warning_counts)}</p>
          <table className="catalog-table"><thead><tr><th>Индекс</th><th>Класс</th><th>Историческая ревизия</th></tr></thead><tbody>{detail.items.map(i=><tr key={i.id}><td>{i.index}</td><td>{i.name} · {i.code}<small>{i.id}</small></td><td>{i.class_revision}</td></tr>)}</tbody></table></>}
        <div className="jobs-actions">{button('Предыдущие детали',()=>readDetail(selected,Math.max(0,detail.offset-20)),detail.offset===0)}<span>{detail.offset} / {detail.total}</span>{button('Следующие детали',()=>readDetail(selected,detail.offset+20),detail.offset+detail.items.length>=detail.total)}</div>
      </div>}
    </section>}
  </div>
}
