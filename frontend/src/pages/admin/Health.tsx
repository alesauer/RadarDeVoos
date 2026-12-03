import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../../api'
import { formatDateTime } from '../../format'
import AdminNav from './AdminNav'
import type { SystemEvent, SystemHealth } from '../../types'

const SOURCES: Record<string, string> = {
  radar_run: 'Consultas de voos',
  notification: 'Avisos',
  task: 'Tarefas do worker',
  api: 'API',
  backup: 'Backup',
  retention: 'Limpeza de dados',
  alert: 'Alertas ao admin',
}
const LEVELS: Record<string, string> = { error: 'Erro', warning: 'Atenção', info: 'Info' }

function ago(iso: string | null) {
  if (!iso) return 'nunca'
  const min = Math.round((Date.now() - Date.parse(iso)) / 60_000)
  if (min < 1) return 'agora há pouco'
  if (min < 60) return `há ${min} min`
  const h = Math.round(min / 60)
  if (h < 48) return `há ${h} h`
  return `há ${Math.round(h / 24)} dias`
}

function bytes(n?: number) {
  if (n == null) return ''
  if (n < 1024 * 1024) return `${(n / 1024).toLocaleString('pt-BR', { maximumFractionDigits: 0 })} KB`
  return `${(n / 1024 / 1024).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB`
}

function Status({ ok, label }: { ok: boolean; label: string }) {
  return <span className={`status ${ok ? 'status-ok' : 'status-bad'}`}><span aria-hidden>{ok ? '✓' : '✕'}</span> {label}</span>
}

export default function Health() {
  const [health, setHealth] = useState<SystemHealth | null>(null)
  const [events, setEvents] = useState<SystemEvent[]>([])
  const [level, setLevel] = useState('')
  const [source, setSource] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api.get<{ health: SystemHealth }>('/v1/admin/health')
      .then((d) => { setHealth(d.health); setError(null) })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
  }, [])

  const loadEvents = useCallback(() => {
    const q = new URLSearchParams({ limit: '100' })
    if (level) q.set('level', level)
    if (source) q.set('source', source)
    api.get<{ events: SystemEvent[] }>(`/v1/admin/events?${q}`).then((d) => setEvents(d.events)).catch(() => {})
  }, [level, source])

  useEffect(load, [load])
  useEffect(loadEvents, [loadEvents])

  async function testAlert() {
    setBusy(true); setMessage(null)
    try {
      const r = await api.post<{ sent: number; total: number }>('/v1/admin/alerts/test')
      setMessage({ ok: true, text: `Alerta de teste enviado (${r.sent} de ${r.total}).` })
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : 'Falha ao enviar.' })
    } finally {
      setBusy(false); load(); loadEvents()
    }
  }

  if (error) return <p className="notice" role="alert">{error}</p>
  if (!health) return <p className="muted" role="status">Carregando…</p>
  const h = health
  const backupOk = h.backup.last_success_at != null && Date.now() - Date.parse(h.backup.last_success_at) < h.backup.max_age_hours * 3_600_000

  return (
    <section className="profile">
      <AdminNav />
      <div className="page-head">
        <h1>Saúde do sistema</h1>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => { load(); loadEvents() }}>Atualizar</button>
      </div>
      {message && <p className={`notice ${message.ok ? 'notice-ok' : ''}`} role={message.ok ? 'status' : 'alert'}>{message.text}</p>}

      {h.status === 'ok' ? (
        <p className="notice notice-ok" role="status">Tudo certo nas últimas 24 horas.</p>
      ) : (
        <div className="notice" role="alert">
          <strong>Precisa de atenção:</strong>
          <ul className="plain-list">{h.problems.map((p) => <li key={p}>{p}</li>)}</ul>
        </div>
      )}

      <section className="card profile-section">
        <h2>Últimas 24 horas</h2>
        <dl className="stats stats-4">
          <div><dt>Consultas</dt><dd>{h.last_24h.runs}</dd></div>
          <div><dt>Consultas com falha</dt><dd>{h.last_24h.runs_failed}<small>{h.last_24h.runs_partial ? ` + ${h.last_24h.runs_partial} parciais` : ''}</small></dd></div>
          <div><dt>Avisos enviados</dt><dd>{h.last_24h.notifications_sent}</dd></div>
          <div><dt>Avisos com falha</dt><dd>{h.last_24h.notifications_failed}</dd></div>
        </dl>
        <div className="status-row">
          <Status ok={h.worker.overdue_radars === 0} label={h.worker.overdue_radars ? `${h.worker.overdue_radars} radares atrasados` : 'Agendador em dia'} />
          <Status ok={h.worker.heartbeat_at != null && Date.now() - Date.parse(h.worker.heartbeat_at) < 15 * 60_000} label={`Worker: sinal ${ago(h.worker.heartbeat_at)}`} />
          <span className="muted small">Última consulta {ago(h.worker.last_run_at)}</span>
        </div>
      </section>

      <section className="card profile-section">
        <h2>Backup e limpeza</h2>
        <div className="status-row">
          <Status ok={backupOk} label={h.backup.last_success_at ? `Último backup ${ago(h.backup.last_success_at)}` : 'Nenhum backup ainda'} />
          {h.backup.last_success?.uploaded && <span className="status status-ok">✓ Cópia no S3</span>}
        </div>
        {h.backup.last_success && (
          <p className="small muted">
            {h.backup.last_success.file} · {bytes(h.backup.last_success.bytes)} · {h.backup.last_success.kept} arquivos guardados ({h.backup.last_success.keep_days} dias) · {h.backup.last_success_at && formatDateTime(h.backup.last_success_at)}
          </p>
        )}
        {h.backup.last_failure_at && (
          <p className="small"><strong>Última falha</strong> ({formatDateTime(h.backup.last_failure_at)}): {h.backup.last_failure}</p>
        )}
        <p className="small muted">Backup manual no terminal do Dokploy: <code>backup.sh now</code> no serviço <code>backup</code>.</p>
        <p className="small">
          <strong>Limpeza de dados antigos:</strong> {h.retention.last_at ? `${ago(h.retention.last_at)} (${Object.values(h.retention.counts ?? {}).reduce((a, b) => a + b, 0)} registros apagados)` : 'ainda não rodou (roda todo dia às 3h30)'}.
        </p>
        <p className="small muted">
          Preços brutos {h.retention.days.observations} dias · resumo diário {Math.round(h.retention.days.summaries / 365)} anos · avisos {Math.round(h.retention.days.notifications / 30)} meses · logs de falha {h.retention.days.logs} dias.
        </p>
      </section>

      <section className="card profile-section">
        <h2>Integrações e alertas</h2>
        <div className="status-row">
          <Status ok={h.integrations.search} label="Ignav" />
          <Status ok={h.integrations.email} label="E-mail" />
          <Status ok={h.integrations.whatsapp} label="WhatsApp" />
          <span className={`status ${h.integrations.sentry ? 'status-ok' : ''}`}>{h.integrations.sentry ? '✓ Sentry' : 'Sentry desligado (opcional)'}</span>
        </div>
        <p className="small muted">
          Erros viram um alerta por e-mail/WhatsApp para {h.alerts.recipients} administrador{h.alerts.recipients === 1 ? '' : 'es'}, no máximo um a cada {h.alerts.interval_minutes} min. Ligue ou desligue no seu perfil.
        </p>
        <div><button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={testAlert}>Enviar alerta de teste</button></div>
      </section>

      <section className="card profile-section">
        <h2>Eventos</h2>
        <div className="grid-2">
          <div className="field">
            <label htmlFor="ev-level">Tipo</label>
            <select id="ev-level" value={level} onChange={(e) => setLevel(e.target.value)}>
              <option value="">Todos</option>
              {Object.entries(LEVELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="ev-source">Origem</label>
            <select id="ev-source" value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="">Todas</option>
              {Object.entries(SOURCES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
        </div>
        {events.length === 0 ? <p className="muted small">Nenhum evento nos últimos 30 dias.</p> : (
          <ul className="event-list">
            {events.map((e) => (
              <li key={e.id} className={`event event-${e.level}`}>
                <div className="event-head">
                  <span className={`badge badge-${e.level}`}>{LEVELS[e.level] ?? e.level}</span>
                  <span className="small muted">{SOURCES[e.source] ?? e.source} · {formatDateTime(e.created_at)}</span>
                </div>
                <p className="small">{e.message}</p>
                {e.detail && Object.keys(e.detail).length > 0 && (
                  <details className="small"><summary>Detalhes</summary><pre>{JSON.stringify(e.detail, null, 2)}</pre></details>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </section>
  )
}
