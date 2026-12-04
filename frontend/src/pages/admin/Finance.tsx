import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, API_URL, ApiError, tokens } from '../../api'
import { formatDateTime, formatMoney } from '../../format'
import AdminNav from './AdminNav'
import { ago, num, pct, usd } from './util'

type PaymentRow = {
  id: number
  invoice_id: string
  number: string | null
  user_id: number | null
  name: string | null
  email: string | null
  status: string
  status_label: string
  reason_label: string | null
  amount_due: number
  amount_paid: number
  amount_refunded: number
  fee: number | null
  net: number
  attempt_count: number
  failure_message: string | null
  hosted_invoice_url: string | null
  created_at: string | null
  paid_at: string | null
  failed_at: string | null
}

type Month = {
  month: string
  gross: number
  refunds: number
  fees: number
  net: number
  payments: number
  failed: number
  new_subscribers: number
  cancellations: number
  signups: number
  ignav_queries: number
  ignav_usd: number
  ignav_brl: number
  margin: number
}

type Conversion = { trial_ended: number; converted: number; rate: number | null }

type FinanceData = {
  enabled: boolean
  last_sync: string | null
  price_brl: number
  usd_brl_rate: number
  kpis: {
    mrr: number
    arr: number
    arpu: number | null
    paying: number
    revenue_month: number
    net_month: number
    revenue_prev_month: number
    growth_percent: number | null
    lifetime_gross: number
    lifetime_net: number
    lifetime_refunds: number
    lifetime_fees: number
    churn_30d: number | null
    cancellations_30d: number
    renewals_7d: number
    renewals_7d_amount: number
  }
  subscribers: {
    active: number
    pro: number
    app_trial: number
    stripe_trial: number
    canceling: number
    past_due: number
    unpaid: number
    canceled: number
    expired_without_plan: number
    never_subscribed_expired: number
    by_status: { status: string; label: string; users: number }[]
  }
  conversion: { all_time: Conversion; last_30d: Conversion }
  ignav: {
    month_queries: number
    month_usd: number
    month_brl: number
    projected_month_brl: number
    cost_per_paying_brl: number | null
    share_of_revenue: number | null
    margin_month: number
  }
  months: Month[]
  delinquent: {
    user_id: number | null
    name: string | null
    email: string | null
    status: string
    status_label: string
    current_period_end: string | null
    last_payment: PaymentRow | null
  }[]
  failed_payments: PaymentRow[]
  recent_payments: PaymentRow[]
}

const STATUS_FILTERS: Record<string, string> = {
  '': 'Todas as situações',
  paid: 'Pagos',
  failed: 'Falharam',
  open: 'Em aberto',
  refunded: 'Reembolsados',
  uncollectible: 'Não cobráveis',
  void: 'Anulados',
}

const brl = (v: number) => formatMoney(v)

function monthLabel(ym: string) {
  const [y, m] = ym.split('-').map(Number)
  const name = new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString('pt-BR', { month: 'short', timeZone: 'UTC' }).replace('.', '')
  return `${name}/${String(y).slice(2)}`
}

function paymentBadge(status: string) {
  if (status === 'paid') return 'status status-ok'
  if (status === 'failed' || status === 'uncollectible') return 'status status-bad'
  return 'status'
}

export default function Finance() {
  const [data, setData] = useState<FinanceData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [syncing, setSyncing] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    api.get<FinanceData>('/v1/admin/finance')
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
  }, [])

  async function sync() {
    setSyncing(true)
    setNotice(null)
    try {
      const r = await api.post<{ result: { invoices: number; charges: number }; report: FinanceData }>('/v1/admin/finance/sync')
      setData(r.report)
      setNotice(`Sincronizado com o Stripe: ${r.result.invoices} fatura(s) e ${r.result.charges} cobrança(s) conferidas.`)
    } catch (e) {
      setNotice(e instanceof ApiError ? e.message : 'Não foi possível sincronizar.')
    } finally {
      setSyncing(false)
    }
  }

  return (
    <section className="profile">
      <AdminNav />
      <div className="page-head">
        <h1>Financeiro</h1>
        <button type="button" className="btn btn-secondary btn-sm" onClick={sync} disabled={syncing}>
          {syncing ? 'Sincronizando…' : 'Sincronizar com o Stripe'}
        </button>
      </div>
      {notice && <p className="notice" role="status">{notice}</p>}
      {error && <p className="notice" role="alert">{error}</p>}
      {!data && !error && <p className="muted" role="status">Carregando…</p>}
      {data && <Body d={data} />}
    </section>
  )
}

function Body({ d }: { d: FinanceData }) {
  const k = d.kpis
  const s = d.subscribers
  return (
    <>
      <p className="small muted">
        {d.enabled ? 'Stripe ligado.' : 'Stripe desligado (sem STRIPE_SECRET_KEY / STRIPE_PRICE_ID_PRO).'}{' '}
        Última sincronização: {ago(d.last_sync)}. Os pagamentos chegam pelo webhook e são conferidos todo dia às 4h15 (UTC).
      </p>

      <section className="card profile-section">
        <h2>Receita</h2>
        <dl className="stats stats-4">
          <div><dt>MRR</dt><dd>{brl(k.mrr)}<small> · ARR {brl(k.arr)}</small></dd></div>
          <div><dt>Assinantes pagantes</dt><dd>{num(k.paying)}<small>{k.arpu != null ? ` · ticket ${brl(k.arpu)}` : ''}</small></dd></div>
          <div>
            <dt>Recebido no mês</dt>
            <dd>{brl(k.revenue_month)}<small>{k.growth_percent != null ? ` · ${k.growth_percent >= 0 ? '+' : ''}${pct(k.growth_percent)} vs mês anterior` : ` · mês anterior ${brl(k.revenue_prev_month)}`}</small></dd>
          </div>
          <div><dt>Líquido no mês</dt><dd>{brl(k.net_month)}<small> (sem taxas e reembolsos)</small></dd></div>
          <div><dt>Total recebido</dt><dd>{brl(k.lifetime_gross)}<small> · líquido {brl(k.lifetime_net)}</small></dd></div>
          <div><dt>Taxas do Stripe</dt><dd>{brl(k.lifetime_fees)}<small> · reembolsos {brl(k.lifetime_refunds)}</small></dd></div>
          <div><dt>Renovações em 7 dias</dt><dd>{num(k.renewals_7d)}<small> · {brl(k.renewals_7d_amount)}</small></dd></div>
          <div><dt>Churn 30 dias</dt><dd>{pct(k.churn_30d)}<small> · {k.cancellations_30d} cancelamento(s)</small></dd></div>
        </dl>
      </section>

      <section className="card profile-section">
        <h2>Receita × custo da Ignav por mês</h2>
        <MonthBars months={d.months} />
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>Mês</th><th>Recebido</th><th>Reembolsos</th><th>Taxas</th><th>Líquido</th><th>Ignav</th><th>Margem</th><th>Novos</th><th>Cancel.</th><th>Falhas</th></tr>
            </thead>
            <tbody>
              {[...d.months].reverse().map((m) => (
                <tr key={m.month}>
                  <td className="mono">{monthLabel(m.month)}</td>
                  <td>{brl(m.gross)}<small className="muted"> ({m.payments})</small></td>
                  <td>{m.refunds ? brl(m.refunds) : '—'}</td>
                  <td>{m.fees ? brl(m.fees) : '—'}</td>
                  <td>{brl(m.net)}</td>
                  <td title={`${num(m.ignav_queries)} consultas · ${usd(m.ignav_usd)}`}>{brl(m.ignav_brl)}</td>
                  <td className={m.margin < 0 ? 'negative' : ''}>{brl(m.margin)}</td>
                  <td>{m.new_subscribers}</td>
                  <td>{m.cancellations}</td>
                  <td>{m.failed}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted">Custo da Ignav convertido a R$ {d.usd_brl_rate.toLocaleString('pt-BR', { minimumFractionDigits: 2 })} por dólar. Ajuste a cotação em <Link to="/admin/configuracoes">Configurações</Link>.</p>
      </section>

      <section className="card profile-section">
        <h2>Custo da Ignav no mês</h2>
        <dl className="stats stats-4">
          <div><dt>Gasto até agora</dt><dd>{brl(d.ignav.month_brl)}<small> · {usd(d.ignav.month_usd)}</small></dd></div>
          <div><dt>Projeção do mês</dt><dd>{brl(d.ignav.projected_month_brl)}</dd></div>
          <div><dt>Custo por pagante</dt><dd>{d.ignav.cost_per_paying_brl != null ? brl(d.ignav.cost_per_paying_brl) : '—'}<small>{d.price_brl ? ` de ${brl(d.price_brl)}` : ''}</small></dd></div>
          <div><dt>% da receita líquida</dt><dd>{pct(d.ignav.share_of_revenue)}<small> · margem {brl(d.ignav.margin_month)}</small></dd></div>
        </dl>
      </section>

      <section className="card profile-section">
        <h2>Assinantes</h2>
        <dl className="stats stats-4">
          <div><dt>Ativos</dt><dd>{num(s.active)}<small>{s.canceling ? ` · ${s.canceling} cancelando` : ''}</small></dd></div>
          <div><dt>Em teste grátis</dt><dd>{num(s.app_trial)}<small>{s.stripe_trial ? ` · ${s.stripe_trial} no Stripe` : ''}</small></dd></div>
          <div><dt>Inadimplentes</dt><dd>{num(s.past_due + s.unpaid)}<small>{s.unpaid ? ` · ${s.unpaid} não pagas` : ''}</small></dd></div>
          <div><dt>Cancelados</dt><dd>{num(s.canceled)}</dd></div>
          <div><dt>Teste acabou sem assinar</dt><dd>{num(s.never_subscribed_expired)}<small> · {s.expired_without_plan} sem plano</small></dd></div>
          <div><dt>Conversão do teste</dt><dd>{pct(d.conversion.all_time.rate)}<small> · {d.conversion.all_time.converted} de {d.conversion.all_time.trial_ended}</small></dd></div>
          <div><dt>Conversão 30 dias</dt><dd>{pct(d.conversion.last_30d.rate)}<small> · {d.conversion.last_30d.converted} de {d.conversion.last_30d.trial_ended}</small></dd></div>
          <div><dt>Status no Stripe</dt><dd style={{ fontSize: '0.85rem' }}>{s.by_status.length ? s.by_status.map((x) => `${x.label}: ${x.users}`).join(' · ') : '—'}</dd></div>
        </dl>
      </section>

      <section className="card profile-section">
        <h2>Inadimplentes</h2>
        {d.delinquent.length === 0 ? <p className="muted small">Ninguém com pagamento pendente.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Cliente</th><th>Situação</th><th>Último valor</th><th>Tentativas</th><th>Motivo</th><th>Fim do período</th></tr></thead>
              <tbody>
                {d.delinquent.map((u) => (
                  <tr key={u.user_id ?? u.email}>
                    <td>{u.user_id ? <Link to={`/admin/usuarios/${u.user_id}`}>{u.name ?? u.email}</Link> : u.email}</td>
                    <td><span className="status status-bad">{u.status_label}</span></td>
                    <td>{u.last_payment ? brl(u.last_payment.amount_due) : '—'}</td>
                    <td>{u.last_payment?.attempt_count ?? '—'}</td>
                    <td className="small">{u.last_payment?.failure_message ?? '—'}</td>
                    <td>{u.current_period_end ? formatDateTime(u.current_period_end) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <h3 className="small mono">Falhas de pagamento (30 dias)</h3>
        {d.failed_payments.length === 0 ? <p className="muted small">Nenhuma falha nos últimos 30 dias.</p> : <PaymentsTable rows={d.failed_payments} />}
      </section>

      <Payments />
    </>
  )
}

function MonthBars({ months }: { months: Month[] }) {
  const max = Math.max(1, ...months.flatMap((m) => [m.net, m.ignav_brl]))
  return (
    <figure className="money-bars" aria-label="Receita líquida e custo da Ignav por mês">
      <div className="money-bars-plot">
        {months.map((m) => (
          <div key={m.month} title={`${monthLabel(m.month)}: líquido ${brl(m.net)} · Ignav ${brl(m.ignav_brl)} · margem ${brl(m.margin)}`}>
            <span className="bar-rev" style={{ height: `${(Math.max(m.net, 0) / max) * 100}%` }} />
            <span className="bar-cost" style={{ height: `${(m.ignav_brl / max) * 100}%` }} />
            <small>{monthLabel(m.month)}</small>
          </div>
        ))}
      </div>
      <figcaption className="small muted">
        <i className="legend bar-rev" /> Receita líquida <i className="legend bar-cost" /> Custo da Ignav (R$)
      </figcaption>
    </figure>
  )
}

function PaymentsTable({ rows }: { rows: PaymentRow[] }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead><tr><th>Data</th><th>Cliente</th><th>Tipo</th><th>Valor</th><th>Taxa</th><th>Líquido</th><th>Situação</th><th>Fatura</th></tr></thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.id}>
              <td>{formatDateTime(p.paid_at ?? p.failed_at ?? p.created_at ?? '')}</td>
              <td>{p.user_id ? <Link to={`/admin/usuarios/${p.user_id}`}>{p.name ?? p.email}</Link> : (p.email ?? '—')}</td>
              <td className="small">{p.reason_label ?? '—'}</td>
              <td>{brl(p.status === 'paid' || p.status === 'refunded' ? p.amount_paid : p.amount_due)}{p.amount_refunded ? <small className="muted"> (−{brl(p.amount_refunded)})</small> : null}</td>
              <td>{p.fee != null ? brl(p.fee) : '—'}</td>
              <td>{p.status === 'paid' || p.status === 'refunded' ? brl(p.net) : '—'}</td>
              <td>
                <span className={paymentBadge(p.status)}>{p.status_label}</span>
                {p.status === 'failed' && <small className="muted"> {p.attempt_count} tentativa(s){p.failure_message ? ` · ${p.failure_message}` : ''}</small>}
              </td>
              <td>{p.hosted_invoice_url ? <a href={p.hosted_invoice_url} target="_blank" rel="noreferrer">{p.number ?? 'ver'}</a> : (p.number ?? '—')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Payments() {
  const [rows, setRows] = useState<PaymentRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [limit, setLimit] = useState(30)

  useEffect(() => {
    const t = setTimeout(() => setQuery(q), 300)
    return () => clearTimeout(t)
  }, [q])

  const params = useCallback(() => {
    const p = new URLSearchParams()
    if (query) p.set('q', query)
    if (status) p.set('status', status)
    return p
  }, [query, status])

  useEffect(() => {
    const p = params()
    p.set('limit', String(limit))
    api.get<{ payments: PaymentRow[] }>(`/v1/admin/finance/payments?${p}`)
      .then((d) => { setRows(d.payments); setError(null) })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
  }, [params, limit])

  async function exportCsv() {
    try {
      const resp = await fetch(`${API_URL}/v1/admin/finance/payments.csv?${params()}`, {
        headers: tokens.access ? { Authorization: `Bearer ${tokens.access}` } : {},
      })
      if (!resp.ok) throw new Error()
      const url = URL.createObjectURL(await resp.blob())
      const a = document.createElement('a')
      a.href = url
      a.download = `pagamentos-${new Date().toISOString().slice(0, 10)}.csv`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      setError('Não foi possível baixar o CSV. Recarregue a página e tente de novo.')
    }
  }

  return (
    <section className="card profile-section">
      <div className="page-head">
        <h2>Pagamentos</h2>
        <button type="button" className="btn btn-secondary btn-sm" onClick={exportCsv}>Exportar CSV</button>
      </div>
      <div className="filters filters-2">
        <input type="search" placeholder="Buscar por nome, e-mail ou nº da fatura" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar pagamentos" />
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Situação">
          {Object.entries(STATUS_FILTERS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </div>
      {error && <p className="notice" role="alert">{error}</p>}
      {rows == null ? <p className="muted small">Carregando…</p> : rows.length === 0
        ? <p className="muted small">Nenhum pagamento registrado{query || status ? ' com esse filtro' : ''}. Se você já tem assinantes, clique em "Sincronizar com o Stripe".</p>
        : <PaymentsTable rows={rows} />}
      {rows != null && rows.length >= limit && (
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => setLimit((n) => n + 100)}>Mostrar mais</button>
      )}
    </section>
  )
}
