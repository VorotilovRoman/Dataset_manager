import { useEffect, useState } from 'react'
import { Activity, ArrowRightLeft, Check, CircleAlert, Copy, Database, HardDrive, RefreshCw, Server, ShieldCheck } from 'lucide-react'
import { getStorageStatus, runSelfTest } from '../../shared/api/client'
import type { SelfTestResult, StorageStatus } from '../../shared/types/storage'

interface Props { token: string }

export default function StoragePanel({ token }: Props) {
  const [status, setStatus] = useState<StorageStatus | null>(null)
  const [result, setResult] = useState<SelfTestResult | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [checking, setChecking] = useState(false)

  async function refresh() {
    if (!token) return
    setLoading(true)
    setError('')
    try { setStatus(await getStorageStatus(token)) }
    catch (e) { setError(e instanceof Error ? e.message : 'Ошибка подключения'); setStatus(null) }
    finally { setLoading(false) }
  }

  useEffect(() => { void refresh() }, [token]) // rerun when user connects

  async function verify() {
    setChecking(true)
    setError('')
    setResult(null)
    try { setResult(await runSelfTest(token)); await refresh() }
    catch (e) { setError(e instanceof Error ? e.message : 'Ошибка проверки') }
    finally { setChecking(false) }
  }

  if (!token) return (
    <section className="empty-state">
      <ShieldCheck size={40} strokeWidth={1.5} />
      <h2>Подключите backend</h2>
      <p>Введите API-токен в верхней панели — он задаётся в <code>.env</code>. Затем можно проверить соединение и хранилище.</p>
    </section>
  )

  return (
    <div className="storage-view">
      <div className="section-heading">
        <div><h2>Хранилище данных</h2><p>Текущая конфигурация сервера и доступность постоянного хранилища.</p></div>
        <button className="button subtle" disabled={loading} onClick={() => void refresh()}><RefreshCw size={16} className={loading ? 'spin' : ''} /> Обновить</button>
      </div>

      {error && <div role="alert" className="alert"><CircleAlert size={18} />{error}</div>}
      {!status && !error && <div className="loading-line">Запрашиваем состояние backend…</div>}
      {status && <>
        <div className="metric-grid">
          <article className="metric-card"><div className="metric-icon"><Database size={19}/></div><span>Режим хранения</span><strong>{status.mode.toUpperCase()}</strong><small>{status.provider}</small></article>
          <article className="metric-card"><div className="metric-icon"><Activity size={19}/></div><span>Состояние</span><strong className="ready"><span className="ready-dot"/> {status.state === 'ready' ? 'Готово' : status.state}</strong><small>Схема v{status.schema_version}</small></article>
          <article className="metric-card"><div className="metric-icon"><Server size={19}/></div><span>Записи</span><strong>{status.records_count.toLocaleString('ru-RU')}</strong><small>Объекты каталога</small></article>
          <article className="metric-card"><div className="metric-icon"><HardDrive size={19}/></div><span>Оригиналы</span><strong>{status.blobs_count.toLocaleString('ru-RU')}</strong><small>Бинарные объекты</small></article>
        </div>
        <section className="panel section-test">
          <div className="panel-head"><div className="illustration"><ArrowRightLeft size={20}/></div><div><h3>Проверка чтения и записи</h3><p>Создаёт временные тестовые метаданные и бинарный объект, считывает, сверяет и удаляет их.</p></div></div>
          <button className="button primary" disabled={checking} onClick={() => void verify()}>{checking ? <RefreshCw className="spin" size={16}/> : <ShieldCheck size={16}/>} {checking ? 'Проверка…' : 'Запустить проверку'}</button>
          {result?.ok && <div className="success-result"><Check size={18}/><div><b>Чтение и запись работают</b><small>Проверены JSON, бинарные данные, SHA-256 и очистка временных объектов.</small><code>SHA-256: {result.sha256}</code></div><button aria-label="Скопировать SHA-256" className="icon-button" onClick={() => void navigator.clipboard?.writeText(result.sha256)}><Copy size={16}/></button></div>}
        </section>
        <section className="panel config-panel"><h3>Активная конфигурация</h3><div className="config-table">
          {Object.entries(status.details).map(([name, value]) => <div key={name}><span>{name}</span><code>{value}</code></div>)}
          <div><span>API</span><code>/api/v1</code></div><div><span>Секреты</span><span>Не передаются клиенту</span></div>
        </div></section>
      </>}
    </div>
  )
}
