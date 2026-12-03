import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api'
import { formatDateTime } from '../../format'
import AdminNav from './AdminNav'
import type { AuditEntry } from './types'

function describe(detail: Record<string, unknown> | null) {
  if (!detail) return null
  return Object.entries(detail).map(([k, v]) => {
    if (v && typeof v === 'object' && 'to' in (v as object)) {
      const c = v as { from?: unknown; to?: unknown }
      return `${k}: ${JSON.stringify(c.from ?? '—')} → ${JSON.stringify(c.to)}`
    }
    return `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`
  }).join(' · ')
}

export default function Audit() {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null)
  const [actions, setActions] = useState<Record<string, string>>({})
  const [action, setAction] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const q = new URLSearchParams({ limit: '200' })
    if (action) q.set('action', action)
    api.get<{ entries: AuditEntry[]; actions: Record<string, string> }>(`/v1/admin/audit?${q}`)
      .then((d) => { setEntries(d.entries); setActions(d.actions) })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
  }, [action])

  return (
    <section className="profile">
      <AdminNav />
      <div className="page-head"><h1>Auditoria</h1></div>
      <p className="small muted">Tudo o que os administradores fizeram nesta área: bloqueios, exclusões, limites e configurações.</p>
      <div className="filters">
        <div className="field">
          <label htmlFor="a-action">Ação</label>
          <select id="a-action" value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="">Todas</option>
            {Object.entries(actions).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      </div>
      {error && <p className="notice" role="alert">{error}</p>}
      {entries && entries.length === 0 && <p className="muted">Nenhuma ação registrada ainda.</p>}
      {entries && entries.length > 0 && (
        <ul className="event-list">
          {entries.map((e) => (
            <li key={e.id} className="event event-info">
              <div className="event-head">
                <span className="badge">{e.label}</span>
                <span className="small muted">{formatDateTime(e.created_at)} · {e.admin_email}</span>
              </div>
              {e.target_label && (
                <p className="small">
                  Usuário: {e.target_user_id ? <Link to={`/admin/usuarios/${e.target_user_id}`}>{e.target_label}</Link> : `${e.target_label} (excluído)`}
                </p>
              )}
              {e.detail && <p className="small muted">{describe(e.detail)}</p>}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
