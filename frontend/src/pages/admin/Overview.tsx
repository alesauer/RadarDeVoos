import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api'
import { formatMoney } from '../../format'
import AdminNav from './AdminNav'
import type { Overview as OverviewData } from './types'
import { channelLabel, DailyBars, num, pct, usd } from './util'

function monthLabel(ym: string) {
  const [y, m] = ym.split('-').map(Number)
  const name = new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString('pt-BR', { month: 'short', timeZone: 'UTC' }).replace('.', '')
  return `${name}/${String(y).slice(2)}`
}

export default function Overview() {
  const [data, setData] = useState<OverviewData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.get<OverviewData>('/v1/admin/overview')
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
  }, [])

  return (
    <section className="profile">
      <AdminNav />
      <div className="page-head"><h1>Visão geral</h1></div>
      {error && <p className="notice" role="alert">{error}</p>}
      {!data && !error && <p className="muted" role="status">Carregando…</p>}
      {data && <Body d={data} />}
    </section>
  )
}

function Body({ d }: { d: OverviewData }) {
  const funnelTop = Math.max(1, d.funnel[0]?.users ?? 1)
  const maxMonth = Math.max(1, ...d.routes.departure_months.map((m) => m.radars))
  const channels = Object.entries(d.notifications.channels)
  return (
    <>
      <section className="card profile-section">
        <h2>Usuários</h2>
        <dl className="stats stats-4">
          <div><dt>Cadastrados</dt><dd>{num(d.users.total)}<small>{d.users.blocked ? ` · ${d.users.blocked} bloq.` : ''}</small></dd></div>
          <div><dt>Novos (7 / 30 dias)</dt><dd>{d.users.new_7d}<small> / {d.users.new_30d}</small></dd></div>
          <div><dt>Ativos hoje</dt><dd>{d.users.active_1d}</dd></div>
          <div><dt>Ativos 7 / 30 dias</dt><dd>{d.users.active_7d}<small> / {d.users.active_30d}</small></dd></div>
          {d.subscriptions && (
            <div><dt>Assinantes Pro</dt><dd>{num(d.subscriptions.pro)}<small>{d.subscriptions.past_due ? ` · ${d.subscriptions.past_due} pendente(s)` : ''}{d.subscriptions.canceling ? ` · ${d.subscriptions.canceling} cancelando` : ''}</small></dd></div>
          )}
        </dl>
        <div className="grid-2">
          <DailyBars label="Cadastros por dia (30 dias)" data={d.days.map((x) => ({ day: x.day, value: x.signups }))} />
          <DailyBars label="Usuários que abriram o app por dia" data={d.days.map((x) => ({ day: x.day, value: x.active_users }))} />
        </div>
      </section>

      <section className="card profile-section">
        <h2>Funil</h2>
        <ol className="funnel">
          {d.funnel.map((s, i) => {
            const prev = i ? d.funnel[i - 1].users : null
            return (
              <li key={s.step}>
                <div className="funnel-label">
                  <span>{s.step}</span>
                  <strong>{num(s.users)}<small className="muted">{prev ? ` · ${pct(Math.round((s.users / prev) * 1000) / 10)} da etapa anterior` : ''}</small></strong>
                </div>
                <div className="meter"><span style={{ width: `${(s.users / funnelTop) * 100}%` }} /></div>
              </li>
            )
          })}
        </ol>
      </section>

      <section className="card profile-section">
        <h2>Custo da Ignav no mês</h2>
        <dl className="stats">
          <div><dt>Consultas</dt><dd>{num(d.cost.queries_month)}</dd></div>
          <div><dt>Gasto</dt><dd>{usd(d.cost.cost_month_usd)}</dd></div>
          <div><dt>Média por usuário</dt><dd>{usd(d.cost.avg_per_active_user_usd)}<small> (quem consultou)</small></dd></div>
        </dl>
        {d.cost.top_users.length === 0 ? <p className="muted small">Nenhuma consulta cobrada neste mês.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Quem mais consome</th><th>Consultas</th><th>Gasto</th><th>% do mês</th></tr></thead>
              <tbody>
                {d.cost.top_users.map((u) => (
                  <tr key={u.user_id}>
                    <td><Link to={`/admin/usuarios/${u.user_id}`}>{u.name ?? u.email}</Link></td>
                    <td>{num(u.queries)}</td><td>{usd(u.cost_usd)}</td><td>{pct(u.share)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card profile-section">
        <h2>Rotas mais monitoradas</h2>
        <p className="small muted">{d.radars.active} radares ativos de {d.radars.total}.</p>
        {d.routes.routes.length === 0 ? <p className="muted small">Ainda não há radares.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Rota</th><th>Pessoas</th><th>Radares</th><th>Consultas 30d</th><th>Custo 30d</th><th>Menor preço 30d</th></tr></thead>
              <tbody>
                {d.routes.routes.map((r) => (
                  <tr key={`${r.origin}-${r.destination}`}>
                    <td className="mono">{r.origin} → {r.destination}</td>
                    <td>{r.users}</td>
                    <td>{r.radars}<small className="muted">{r.active !== r.radars ? ` (${r.active} ativos)` : ''}</small></td>
                    <td>{num(r.queries_30d)}</td>
                    <td>{usd(r.cost_30d_usd)}</td>
                    <td>{r.best_price_30d != null ? formatMoney(r.best_price_30d) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d.routes.departure_months.length > 0 && (
          <>
            <h3 className="small mono">Mês de ida dos radares</h3>
            <ul className="hbars">
              {d.routes.departure_months.map((m) => (
                <li key={m.month}>
                  <span className="mono small">{monthLabel(m.month)}</span>
                  <div className="meter"><span style={{ width: `${(m.radars / maxMonth) * 100}%` }} /></div>
                  <span className="small">{m.radars}</span>
                </li>
              ))}
            </ul>
          </>
        )}
        {d.routes.origins.length > 0 && (
          <p className="small">
            <strong>Origens:</strong> {d.routes.origins.map(([c, n]) => `${c} (${n})`).join(', ')}<br />
            <strong>Destinos:</strong> {d.routes.destinations.map(([c, n]) => `${c} (${n})`).join(', ')}
          </p>
        )}
      </section>

      <section className="card profile-section">
        <h2>Avisos enviados (30 dias)</h2>
        {channels.length === 0 ? <p className="muted small">Nenhum aviso nos últimos 30 dias.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Canal</th><th>Enviados</th><th>Falharam</th><th>Sem canal</th><th>Na fila</th><th>Entrega</th></tr></thead>
              <tbody>
                {channels.map(([c, s]) => (
                  <tr key={c}>
                    <td>{channelLabel(c)}</td><td>{s.sent}</td><td>{s.failed}</td><td>{s.skipped}</td><td>{s.pending}</td><td>{pct(s.delivery_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <dl className="stats">
          <div><dt>Links de compra enviados</dt><dd>{num(d.notifications.links.sent)}</dd></div>
          <div><dt>Ofertas clicadas</dt><dd>{num(d.notifications.links.clicked)}<small> · {num(d.notifications.links.clicks)} cliques</small></dd></div>
          <div><dt>Taxa de clique</dt><dd>{pct(d.notifications.links.click_rate)}</dd></div>
        </dl>
        <p className="small muted">Os cliques são contados a partir desta versão: os links dos avisos passam pelo app antes de abrir o site de compra.</p>
      </section>
    </>
  )
}
