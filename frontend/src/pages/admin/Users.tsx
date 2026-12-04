import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api'
import { formatDateTime } from '../../format'
import AdminNav from './AdminNav'
import type { AdminUserRow } from './types'
import { ago, Avatar, num, usd } from './util'

const SORTS: Record<string, string> = {
  last_seen: 'Último acesso',
  created: 'Cadastro mais recente',
  cost: 'Gasto no mês',
  queries: 'Consultas (30 dias)',
  radars: 'Radares ativos',
  notifications: 'Avisos recebidos',
  name: 'Nome',
}

export default function Users() {
  const [rows, setRows] = useState<AdminUserRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [sort, setSort] = useState('last_seen')

  useEffect(() => {
    const t = setTimeout(() => setQuery(q), 300)
    return () => clearTimeout(t)
  }, [q])

  useEffect(() => {
    const params = new URLSearchParams({ sort })
    if (query) params.set('q', query)
    if (status) params.set('status', status)
    api.get<{ users: AdminUserRow[] }>(`/v1/admin/users?${params}`)
      .then((d) => { setRows(d.users); setError(null) })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
  }, [query, status, sort])

  return (
    <section className="profile">
      <AdminNav />
      <div className="page-head">
        <h1>Usuários</h1>
        {rows && <span className="muted">{rows.length} {rows.length === 1 ? 'pessoa' : 'pessoas'}</span>}
      </div>
      <div className="filters">
        <div className="field">
          <label htmlFor="u-q">Buscar</label>
          <input id="u-q" type="search" placeholder="Nome ou e-mail" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="u-status">Situação</label>
          <select id="u-status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Todos</option>
            <option value="active">Liberados</option>
            <option value="blocked">Bloqueados</option>
            <option value="pro">Assinantes Pro</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="u-sort">Ordenar por</label>
          <select id="u-sort" value={sort} onChange={(e) => setSort(e.target.value)}>
            {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      </div>
      {error && <p className="notice" role="alert">{error}</p>}
      {!rows && !error && <p className="muted" role="status">Carregando…</p>}
      {rows && rows.length === 0 && <p className="muted">Ninguém encontrado.</p>}
      {rows && rows.length > 0 && (
        <ul className="user-list">
          {rows.map((u) => (
            <li key={u.id}>
              <Link to={`/admin/usuarios/${u.id}`} className={`card user-card ${u.is_blocked ? 'is-blocked' : ''}`}>
                <div className="user-head">
                  <Avatar url={u.avatar_url} name={u.name ?? u.email} />
                  <div className="user-id">
                    <strong>{u.name ?? 'Sem nome'}</strong>
                    <span className="small muted">{u.email}</span>
                  </div>
                  <div className="user-badges">
                    {u.is_admin && <span className="badge badge-info">Admin</span>}
                    {u.subscription?.plan === 'pro' && <span className={`badge ${u.subscription.status === 'past_due' ? 'badge-warning' : 'badge-active'}`}>Pro{u.subscription.status === 'past_due' ? ' · pendente' : ''}</span>}
                    {u.subscription?.access?.state === 'trial' && <span className="badge badge-info">Teste</span>}
                    {u.subscription?.access?.state === 'expired' && <span className="badge badge-paused">Teste encerrado</span>}
                    {u.is_blocked && <span className="badge badge-error">Bloqueado</span>}
                  </div>
                </div>
                <dl className="user-stats">
                  <div><dt>Último acesso</dt><dd title={u.last_seen_at ? formatDateTime(u.last_seen_at) : ''}>{ago(u.last_seen_at)}</dd></div>
                  <div><dt>Cadastro</dt><dd>{u.created_at ? formatDateTime(u.created_at).split(' ')[0].replace(',', '') : '—'}</dd></div>
                  <div><dt>Radares ativos</dt><dd>{u.radars.active}<small> de {u.radars.total}</small></dd></div>
                  <div><dt>Consultas 30d</dt><dd>{num(u.usage.queries_30d)}</dd></div>
                  <div><dt>Gasto no mês</dt><dd>{usd(u.usage.cost_month_usd)}</dd></div>
                  <div><dt>Avisos</dt><dd>{u.usage.notifications_sent}<small>{u.usage.clicks ? ` · ${u.usage.clicks} ${u.usage.clicks === 1 ? 'clique' : 'cliques'}` : ''}</small></dd></div>
                  <div><dt>Dias de uso 30d</dt><dd>{u.usage.active_days_30d}</dd></div>
                </dl>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
