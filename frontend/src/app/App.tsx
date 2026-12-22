import { useEffect, useRef, useState, type FormEvent } from 'react'
import { localLaunch } from './localLaunch'
import { Activity, Boxes, ChevronDown, Database, FolderKanban, Images, Layers3, LogOut, Menu, Settings2, ShieldCheck, Tag, Workflow } from 'lucide-react'
import StoragePanel from '../features/storage-status/StoragePanel'
import CatalogPanel from '../features/projects/CatalogPanel'
import AssetsPanel from '../features/assets/AssetsPanel'
import AnnotationsPanel from '../features/annotations/AnnotationsPanel'
import DatasetsPanel from '../features/datasets/DatasetsPanel'
import JobsPanel from '../features/exports/JobsPanel'
import type { Asset } from '../shared/types/assets'

type View = 'overview' | 'storage' | 'catalog' | 'assets' | 'annotations' | 'datasets' | 'jobs'


const help = {
  "overview": "Подключитесь к серверу. Создайте проект и классы, добавьте изображения в галерее. Затем разметьте снимки, соберите версию датасета и создайте экспорт.",
  "storage": "Проверьте доступность базы и хранилища оригиналов. Если есть ошибка, проверьте подключение и настройки сервера перед загрузкой снимков.",
  "catalog": "Создайте или выберите проект. Добавьте классы объектов и задайте им цвета. Для новых рамок нужны активные классы.",
  "assets": "Выберите проект, загрузите снимки и откройте предпросмотр. Колесо меняет масштаб, средняя кнопка сбрасывает его. Для серии перейдите в «Аннотации».",
  "annotations": "Отметьте снимки на одной или нескольких страницах, задайте имя и тип «Детекция». Нажмите «Открыть серию». Повторный выбор с тем же именем и типом открывает существующие наборы. У каждого снимка своя история.\n\nВыберите класс и BBox. Тяните по пустому месту для новой рамки, за рамку для перемещения, за угол для изменения размера. Shift позволяет рисовать поверх. Рука перемещает вид. Сохраняйте ревизию каждого снимка перед переходом стрелкой.",
  "datasets": "Выберите проект и создайте черновик версии датасета. В галерее отметьте часть снимков или добавьте весь проект независимо от поиска. Для YOLO нажмите «Закрепить разметку YOLO». При нескольких наборах укажите имя серии.\n\nСохраните состав, распределите снимки по выборкам, проверьте версию. Для изменения опубликованной версии создайте новый черновик.",
  "jobs": "Выберите датасет и версию. Для черновика явно разрешите экспорт. YOLO использует закреплённые ревизии детекции или смешанного типа и пропускает снимки без ревизии. Проверьте разбиение и формат изображений. После исправлений создайте новое задание, затем скачайте ZIP."
}

export default function App() {
  const guide = useRef<HTMLDialogElement>(null)
  const [view, setView] = useState<View>('overview')
  const [inputToken, setInputToken] = useState('')
  const [token, setToken] = useState('')
  const [showConnect, setShowConnect] = useState(true)
  const [mobileNav, setMobileNav] = useState(false)
  const [annotationEntry, setAnnotationEntry] = useState<{ projectId: string; asset: Asset } | null>(null)
  const datasetGuard = useRef<() => boolean>(() => true)
  const annotationGuard = useRef<() => boolean>(() => true)

  useEffect(() => {
    let active = true
    void localLaunch().then(localToken => {
      if (active && localToken) {
        setToken(localToken)
        setInputToken('')
        setShowConnect(false)
        setView('storage')
      }
    })
    return () => { active = false }
  }, [])

  function navigate(next: View) {
    if (next !== view && view === 'datasets' && !datasetGuard.current()) return
    if (next !== view && view === 'annotations' && !annotationGuard.current()) return
    if (next === 'annotations' && view !== 'annotations') setAnnotationEntry(null)
    setView(next); setMobileNav(false)
  }
  function annotate(projectId: string, asset: Asset) {
    setAnnotationEntry({ projectId, asset }); setView('annotations'); setMobileNav(false)
  }

  function connect(event: FormEvent) {
    event.preventDefault()
    setToken(inputToken.trim())
    setInputToken('')
    setShowConnect(false)
    setView('storage')
  }

  function disconnect() { if (view === 'datasets' && !datasetGuard.current()) return; if (view === 'annotations' && !annotationGuard.current()) return; setToken(''); setView('overview'); setShowConnect(true) }

  return (
    <div className="layout">
      <aside className={`sidebar ${mobileNav ? 'open' : ''}`}>
        <div className="branding"><div className="brand-mark"><Boxes size={24}/></div><div className="brand-label"><strong>Dataset Manager</strong><small>Image data workspace</small></div></div>
        <div className="nav-title">РАБОЧАЯ ОБЛАСТЬ</div>
        <nav aria-label="Главная навигация">
          <button className={`nav-link ${view === 'overview' ? 'active' : ''}`} onClick={() => navigate('overview')}><Boxes size={18}/> Обзор</button>
          <button className={`nav-link ${view === 'catalog' ? 'active' : ''}`} onClick={() => navigate('catalog')}><FolderKanban size={18}/> Каталог</button>
          <button className={`nav-link ${view === 'assets' ? 'active' : ''}`} onClick={() => navigate('assets')}><Images size={18}/> Галерея</button>
          <button className={`nav-link ${view === 'annotations' ? 'active' : ''}`} onClick={() => navigate('annotations')}><Tag size={18}/> Аннотации</button>
          <button className={`nav-link ${view === 'datasets' ? 'active' : ''}`} onClick={() => navigate('datasets')}><Layers3 size={18}/> Датасеты и версии</button>
          <button className={`nav-link ${view === 'jobs' ? 'active' : ''}`} onClick={() => navigate('jobs')}><Workflow size={18}/> Экспорт и задания</button>
          <div className="nav-title nav-title-second">СИСТЕМА</div>
          <button className={`nav-link ${view === 'storage' ? 'active' : ''}`} onClick={() => navigate('storage')}><Database size={18}/> Хранилище</button>
          <div className="nav-link unavailable" title="Следующие этапы"><Settings2 size={18}/> Настройки <small>Позже</small></div>
        </nav>
        <div className="sidebar-footer"><div className="footer-icon"><ShieldCheck size={16}/></div><span>Этап 6 · Задания</span><strong>v0.6</strong></div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu icon-button" onClick={() => setMobileNav(!mobileNav)} aria-label="Открыть меню"><Menu size={20}/></button>
          <div className="breadcrumb"><span>Рабочая область</span><span className="slash">/</span><b>{view === 'overview' ? 'Обзор' : view === 'catalog' ? 'Каталог' : view === 'assets' ? 'Галерея' : view === 'annotations' ? 'Аннотации' : view === 'datasets' ? 'Датасеты и версии' : view === 'jobs' ? 'Экспорт и задания' : 'Хранилище'}</b></div>
          <div className="top-actions">
            <button className="button subtle" aria-label="Помощь по разделу" title="Помощь по разделу" onClick={() => guide.current?.showModal()}>?</button>
            <dialog ref={guide} aria-label="Помощь по разделу" style={{maxWidth:'min(480px,90vw)',border:'none',borderRadius:12,padding:24}}>
              <h3>Как пользоваться разделом</h3><p style={{whiteSpace:'pre-line',lineHeight:1.6}}>{help[view]}</p>
              <button className="button primary" onClick={() => guide.current?.close()}>Закрыть</button>
            </dialog><div className="environment"><span className="env-dot"/> Локальная среда</div>
            {token && <button className="button subtle" onClick={disconnect}><LogOut size={16}/> Отключиться</button>}
            {!token && <button className="button primary small" onClick={() => setShowConnect(true)}><ShieldCheck size={16}/> Подключиться</button>}
          </div>
        </header>
        <div className="content">
          {view === 'overview' ? <>
            <div className="page-heading"><div className="eyebrow">IMAGE DATASET MANAGER</div><h1>Обзор системы</h1><p>Единая среда для хранения, каталогизации и подготовки датасетов изображений.</p></div>
            <section className="welcome-card"><div className="welcome-icon"><Boxes size={28}/></div><div><div className="eyebrow">ТЕКУЩИЙ ЭТАП РАЗРАБОТКИ</div><h2>Каталог и галерея изображений</h2><p>Управляйте проектами, загружайте оригиналы и просматривайте изображения через единый REST API для SQLite, PostgreSQL и S3/SILO. Диагностика хранилища доступна отдельно.</p><button className="button primary" onClick={() => setView('catalog')}>Открыть каталог <ChevronDown size={16} className="rotated"/></button></div></section>
            <div className="section-heading modules-heading"><div><h2>Модули приложения</h2><p>Структура подготовлена заранее. Модули будут подключаться по этапам ТЗ.</p></div></div>
            <div className="modules-grid"><button className="module-card module-card-button" onClick={() => setView('assets')}><span className="module-icon"><Images size={20}/></span><b>Галерея</b><small>Этап 3 · Доступна</small></button><button className="module-card module-card-button" onClick={() => navigate('jobs')}><span className="module-icon"><Workflow size={20}/></span><b>Экспорт и задания</b><small>Этап 6 · Доступна</small></button></div>
            <section className="footer-note"><Activity size={18}/> Каталог Domain / Project / Class — в разделе «Каталог». Просмотр и загрузка изображений — в «Галерее». Разметка — во вкладке «Аннотации».</section>
          </> : view === 'catalog' ? <CatalogPanel token={token}/> : view === 'assets' ? <AssetsPanel token={token} onAnnotate={annotate}/> : view === 'annotations' ? <AnnotationsPanel token={token} initial={annotationEntry} guard={annotationGuard}/> : view === 'datasets' ? <DatasetsPanel token={token} guard={datasetGuard}/> : view === 'jobs' ? null : <><div className="page-heading"><div className="eyebrow">ИНФРАСТРУКТУРА</div><h1>Диагностика хранилища</h1><p>Доступность, состояние схемы и базовая проверка сохранения данных.</p></div><StoragePanel token={token}/><button className="button primary" onClick={() => navigate('jobs')}>Глубокая диагностика и отчёты</button></>}
          {(token || view === 'jobs') && <div hidden={view !== 'jobs'}><JobsPanel key={token} token={token} active={view === 'jobs'}/></div>}
        </div>
      </main>
      {showConnect && !token && <div className="dialog-backdrop"><form className="connect-dialog" onSubmit={connect}>
        <div className="dialog-icon"><ShieldCheck size={23}/></div><h2>Подключение к API</h2><p>Введите значение <code>API_TOKEN</code> из файла <code>.env</code>. Токен хранится только в памяти текущей страницы.</p>
        <label htmlFor="api-token">API Token</label><input type="password" id="api-token" value={inputToken} autoFocus placeholder="Введите токен" autoComplete="off" onChange={e => setInputToken(e.target.value)} required minLength={12}/>
        <div className="dialog-actions"><button type="button" className="button subtle" onClick={() => setShowConnect(false)}>Позже</button><button type="submit" className="button primary" disabled={inputToken.trim().length < 12}>Подключиться</button></div>
      </form></div>}
    </div>
  )
}
