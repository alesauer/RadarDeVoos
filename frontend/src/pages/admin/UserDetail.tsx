import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError } from '../../api'
import { useAuth } from '../../auth'
import { formatDateTime, formatMoney, formatWindow } from '../../format'
import AdminNav from './AdminNav'
import type { AdminUserDetail } from './types'
import { ago, Avatar, channelLabel, DailyBars, notificationStatus, num, usd } from './util'

export default function UserDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { user: me } = useAuth()
  const [data, setData] = useState<AdminUserDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [limit, setLimit] = useState('')
  const [reason, setReason] = useState('')
  const [confirmBlock, setConfirmBlock] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState('')
  const [showDelete, setShowDelete] = useState(false)

  const load = useCallback(() => {
    api.get<AdminUserDetail>(`/v1/admin/users/${id}`)
      .then((d) => { setData(d); setLimit(d.user.max_active_radars == null ? '' : String(d.user.max_active_radars)); setError(null) })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
  }, [id])
  useEffect(load, [load])

  async function act(fn: () => Promise<unknown>, ok: string) {
    setBusy(true); setMessage(null)
    try {
      await fn()
      setMessage({ ok: true, text: ok })
      load()
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : 'Não foi possível concluir.' })
    } finally {
      setBusy(false)
    }
  }

  if (error) return <section className="profile"><AdminNav /><p className="notice" role="alert">{error}</p></section>
  if (!data) return <section className="profile"><AdminNav /><p className="muted" role="status">Carregando…</p></section>
  const u = data.user
  const isMe = me?.email === u.email
  const protectedAccount = isMe || u.admin_by_env
  const display = u.name ?? u.email

  return (
    <section className="profile">
      <AdminNav />
      <p><Link to="/admin/usuarios" className="small">← Todos os usuários</Link></p>
      <div className="user-head user-head-lg">
        <Avatar url={u.avatar_url} name={display} />
        <div className="user-id">
          <h1>{u.name ?? 'Sem nome'}</h1>
          <span className="muted">{u.email}{u.whatsapp_phone ? ` · WhatsApp +${u.whatsapp_phone}` : ''}</span>
        </div>
        <div className="user-badges">
          {u.is_admin && <span className="badge badge-info">Admin</span>}
          {u.subscription?.plan === 'pro' && <span className="badge badge-active">Pro</span>}
          {u.is_blocked && <span className="badge badge-error">Bloqueado</span>}
        </div>
      </div>
      {message && <p className={`notice ${message.ok ? 'notice-ok' : ''}`} role={message.ok ? 'status' : 'alert'}>{message.text}</p>}
      {u.is_blocked && (
        <p className="notice" role="status">
          Bloqueado {u.blocked_at ? `em ${formatDateTime(u.blocked_at)}` : ''}{u.blocked_reason ? `: ${u.blocked_reason}` : '.'} Não entra no app e os radares não consultam.
        </p>
      )}

      <section className="card profile-section">
        <h2>Acesso e uso</h2>
        <dl className="stats stats-4">
          <div><dt>Último acesso</dt><dd>{ago(u.last_seen_at)}</dd></div>
          <div><dt>Dias de uso (30d)</dt><dd>{data.usage.active_days_30d}</dd></div>
          <div><dt>Gasto no mês</dt><dd>{usd(data.usage.cost_month_usd)}<small> · {num(data.usage.queries_month)} consultas</small></dd></div>
          <div><dt>Gasto 30 dias</dt><dd>{usd(data.usage.cost_30d_usd)}<small> · {num(data.usage.queries_30d)}</small></dd></div>
        </dl>
        <p className="small muted">
          Cadastro {u.created_at ? formatDateTime(u.created_at) : '—'} · último login {u.last_login_at ? formatDateTime(u.last_login_at) : '—'} ·
          avisos por {[u.notify_email && 'e-mail', u.notify_whatsapp && 'WhatsApp'].filter(Boolean).join(' e ') || 'nenhum canal'}
        </p>
        <DailyBars
          label="Consultas cobradas por dia"
          highlightLabel="Dias em que abriu o app"
          data={data.days.map((d) => ({ day: d.day, value: d.queries, highlight: d.active }))}
        />
        <p className="small muted"><span className="key-dot" aria-hidden /> Faixa de cima: dias em que abriu o app ({data.days.filter((d) => d.active).length} de 30).</p>
      </section>

      <section className="card profile-section">
        <h2>Assinatura</h2>
        {u.subscription?.access && (
          <p className="small">
            Acesso: <strong>{{ open: 'liberado (cobrança desligada)', subscribed: 'assinante', admin: 'administrador', trial: 'em teste grátis', expired: 'teste encerrado, sem assinatura' }[u.subscription.access.state]}</strong>
            {u.subscription.access.trial_ends_at && <> · teste {u.subscription.access.state === 'trial' ? 'até' : 'terminou em'} {formatDateTime(u.subscription.access.trial_ends_at)}</>}
            {' '}<button type="button" className="btn btn-link btn-sm" disabled={busy}
              onClick={() => act(() => api.patch(`/v1/admin/users/${u.id}`, { extend_trial_days: 7 }), 'Teste estendido em 7 dias.')}>Estender teste +7 dias</button>
            {u.subscription.access.state === 'trial' && <button type="button" className="btn btn-link btn-sm" disabled={busy}
              onClick={() => act(() => api.patch(`/v1/admin/users/${u.id}`, { end_trial: true }), 'Teste encerrado.')}>Encerrar teste agora</button>}
          </p>
        )}
        {!u.subscription?.status ? (
          <p className="muted small">Nunca assinou.{u.subscription?.stripe_customer_id ? ' Já abriu o checkout do Stripe.' : ''}</p>
        ) : (
          <>
            <dl className="stats stats-4">
              <div><dt>Plano</dt><dd>{u.subscription.plan === 'pro' ? 'Pro' : 'Grátis'}</dd></div>
              <div><dt>Situação no Stripe</dt><dd>{u.subscription.status_label ?? u.subscription.status}</dd></div>
              <div><dt>{u.subscription.cancel_at_period_end ? 'Termina em' : 'Renova em'}</dt><dd>{u.subscription.current_period_end ? formatDateTime(u.subscription.current_period_end).split(' ')[0].replace(',', '') : '—'}</dd></div>
              <div><dt>Radares liberados</dt><dd>{u.effective_max_active}</dd></div>
            </dl>
            <p className="small muted">
              Atualizada {ago(u.subscription.updated_at)}
              {u.subscription.stripe_customer_id && <> · cliente <code>{u.subscription.stripe_customer_id}</code></>}
              {u.subscription.stripe_subscription_id && <> · assinatura <code>{u.subscription.stripe_subscription_id}</code></>}
            </p>
          </>
        )}
      </section>

      <section className="card profile-section">
        <h2>Radares ({data.radars.length})</h2>
        {data.radars.length === 0 ? <p className="muted small">Nenhum radar.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Rota</th><th>Datas</th><th>Situação</th><th>Critério</th><th>Consultas 30d</th><th>Custo 30d</th><th>Ofertas</th><th>Última</th></tr></thead>
              <tbody>
                {data.radars.map((r) => (
                  <tr key={r.id}>
                    <td className="mono">{r.origin} {r.trip_type === 'round_trip' ? '⇄' : '→'} {r.destination}{r.name ? <div className="small muted">{r.name}</div> : null}</td>
                    <td className="small">{formatWindow(r.departure_start, r.departure_end)}{r.return_start ? <> · volta {formatWindow(r.return_start, r.return_end)}</> : null}</td>
                    <td>{r.status === 'active' ? `Ativo · ${r.frequency_hours}h` : 'Pausado'}</td>
                    <td className="small">{[r.max_price != null && `até ${formatMoney(r.max_price)}`, r.discount_percent != null && `${r.discount_percent}% abaixo`].filter(Boolean).join(' ou ')}</td>
                    <td>{num(r.queries_30d)}<small className="muted">{r.cached_30d ? ` +${r.cached_30d} cache` : ''}</small></td>
                    <td>{usd(r.cost_30d_usd)}</td>
                    <td>{r.opportunities}</td>
                    <td className="small">{ago(r.last_run_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card profile-section">
        <h2>Avisos</h2>
        {Object.keys(data.notifications.by_channel).length > 0 && (
          <p className="small">
            {Object.entries(data.notifications.by_channel).map(([c, s]) => (
              <span key={c} className="status-pill">{channelLabel(c)}: {Object.entries(s).map(([k, n]) => `${n} ${notificationStatus(k).toLowerCase()}`).join(', ')}</span>
            ))}
          </p>
        )}
        <p className="small">
          Links de compra: {data.usage.links_sent} enviados, {data.usage.links_clicked} clicados ({data.usage.clicks} cliques)
          {data.usage.last_click_at ? ` · último clique ${ago(data.usage.last_click_at)}` : ''}.
        </p>
        {data.notifications.recent.length === 0 ? <p className="muted small">Nenhum aviso.</p> : (
          <ul className="event-list">
            {data.notifications.recent.map((n) => (
              <li key={n.id} className={`event event-${n.status === 'failed' ? 'error' : n.status === 'sent' ? 'info' : 'warning'}`}>
                <div className="event-head">
                  <span className="badge">{channelLabel(n.channel)}</span>
                  <span className="small muted">{notificationStatus(n.status)} · {formatDateTime(n.created_at)}</span>
                </div>
                {n.subject && <p className="small">{n.subject}</p>}
                {n.error && <p className="small muted">{n.error}</p>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card profile-section">
        <h2>Gestão</h2>
        <form className="inline-form" onSubmit={(e) => {
          e.preventDefault()
          act(() => api.patch(`/v1/admin/users/${u.id}`, { max_active_radars: limit === '' ? null : Number(limit) }), 'Limite salvo.')
        }}>
          <div className="field">
            <label htmlFor="limit">Radares ativos permitidos</label>
            <input id="limit" type="number" min={0} max={100} inputMode="numeric" placeholder={`Limite geral (${u.effective_max_active})`}
              value={limit} onChange={(e) => setLimit(e.target.value)} />
            <span className="small muted">Vazio = limite geral. Hoje vale {u.effective_max_active}.</span>
          </div>
          <button type="submit" className="btn btn-secondary btn-sm" disabled={busy}>Salvar limite</button>
        </form>

        <div className="status-row">
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy}
            onClick={() => act(() => api.post(`/v1/admin/users/${u.id}/pause-radars`), 'Radares ativos pausados.')}>
            Pausar todos os radares
          </button>
          {!u.admin_by_env && !isMe && (
            <button type="button" className="btn btn-secondary btn-sm" disabled={busy}
              onClick={() => act(() => api.patch(`/v1/admin/users/${u.id}`, { is_admin: !u.is_admin }), u.is_admin ? 'Acesso de admin removido.' : 'Agora é administrador.')}>
              {u.is_admin ? 'Tirar acesso de admin' : 'Tornar administrador'}
            </button>
          )}
          {u.admin_by_env && <span className="small muted">Admin pelo ADMIN_EMAILS (só muda no Dokploy).</span>}
        </div>

        {!protectedAccount && (u.is_blocked ? (
          <div><button type="button" className="btn btn-secondary btn-sm" disabled={busy}
            onClick={() => act(() => api.post(`/v1/admin/users/${u.id}/unblock`), 'Conta reativada.')}>Reativar conta</button></div>
        ) : confirmBlock ? (
          <form className="inline-form" onSubmit={(e) => {
            e.preventDefault()
            act(() => api.post(`/v1/admin/users/${u.id}/block`, { reason }), 'Conta bloqueada.').then(() => { setConfirmBlock(false); setReason('') })
          }}>
            <div className="field">
              <label htmlFor="reason">Motivo (opcional, só para os admins)</label>
              <input id="reason" maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
            </div>
            <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>Confirmar bloqueio</button>
            <button type="button" className="btn btn-link btn-sm" onClick={() => setConfirmBlock(false)}>Cancelar</button>
          </form>
        ) : (
          <div><button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => setConfirmBlock(true)}>Bloquear conta</button></div>
        ))}

        {!protectedAccount && (showDelete ? (
          <form className="inline-form danger-zone" onSubmit={(e) => {
            e.preventDefault()
            setBusy(true)
            api.delWithBody(`/v1/admin/users/${u.id}`, { confirm: confirmDelete })
              .then(() => navigate('/admin/usuarios'))
              .catch((err) => setMessage({ ok: false, text: err instanceof ApiError ? err.message : 'Não foi possível excluir.' }))
              .finally(() => setBusy(false))
          }}>
            <div className="field">
              <label htmlFor="confirm-del">Digite o e-mail <strong>{u.email}</strong> para excluir a conta, os radares e os avisos. Não dá para desfazer.</label>
              <input id="confirm-del" autoComplete="off" value={confirmDelete} onChange={(e) => setConfirmDelete(e.target.value)} />
            </div>
            <button type="submit" className="btn btn-primary btn-sm" disabled={busy || confirmDelete.trim().toLowerCase() !== u.email.toLowerCase()}>Excluir definitivamente</button>
            <button type="button" className="btn btn-link btn-sm" onClick={() => { setShowDelete(false); setConfirmDelete('') }}>Cancelar</button>
          </form>
        ) : (
          <div><button type="button" className="btn btn-secondary btn-sm danger" disabled={busy} onClick={() => setShowDelete(true)}>Excluir conta…</button></div>
        ))}
        {protectedAccount && <p className="small muted">{isMe ? 'Esta é a sua conta: bloqueio e exclusão ficam desativados aqui.' : 'Conta protegida pelo ADMIN_EMAILS.'}</p>}
      </section>

      {data.audit.length > 0 && (
        <section className="card profile-section">
          <h2>Histórico de ações dos admins</h2>
          <ul className="plain-list small">
            {data.audit.map((a) => <li key={a.id}>{formatDateTime(a.created_at)} · {a.label} · {a.admin_email}</li>)}
          </ul>
        </section>
      )}
    </section>
  )
}
