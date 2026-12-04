import { useEffect, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth'
import { api, ApiError } from '../api'
import { formatDateTime, formatMoney } from '../format'
import { useBilling } from '../billing'
import type { Preferences, Usage } from '../types'

function formatPhone(digits: string | null) {
  if (!digits) return ''
  const m = digits.match(/^55(\d{2})(\d{4,5})(\d{4})$/)
  return m ? `(${m[1]}) ${m[2]}-${m[3]}` : `+${digits}`
}

const usd = (v: number) => formatMoney(v, 'USD')
const num = (v: number) => v.toLocaleString('pt-BR')

function UsageCard({ usage, alert, onToggle, busy }: { usage: Usage; alert: boolean; onToggle: (v: boolean) => void; busy: boolean }) {
  const pct = Math.min(usage.percent, 100)
  const max = Math.max(1, ...usage.daily.map((d) => d.queries))
  return (
    <section className="card profile-section">
      <h2>Consumo da Ignav</h2>
      <p className="muted small">Mês {usage.month}. A Ignav cobra {usd(usage.cost_per_1000_usd)} por 1.000 consultas; respostas do cache não são cobradas.</p>
      <div className={`meter ${usage.exceeded ? 'meter-full' : usage.alert ? 'meter-warn' : ''}`} role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label="Uso do teto mensal">
        <span style={{ width: `${pct}%` }} />
      </div>
      <p className="small">
        <strong>{usd(usage.spent_usd)}</strong> de {usage.budget_usd > 0 ? usd(usage.budget_usd) : 'sem teto'}
        {usage.budget_usd > 0 && ` (${usage.percent.toLocaleString('pt-BR')}%)`}
        {usage.exceeded && ' · teto atingido: consultas paradas até o próximo mês'}
      </p>
      <dl className="stats stats-4">
        <div><dt>Consultas</dt><dd>{num(usage.queries)}</dd></div>
        <div><dt>Do cache</dt><dd>{num(usage.cached_queries)}</dd></div>
        <div><dt>Falhas</dt><dd>{num(usage.failed_queries)}</dd></div>
        <div><dt>Previsão do mês</dt><dd>{usd(usage.projected_usd)}</dd></div>
      </dl>
      {usage.daily.length > 0 && (
        <div className="daily" aria-label="Consultas por dia">
          {usage.daily.map((d) => (
            <div key={d.day} title={`${d.day}: ${num(d.queries)} consultas`}>
              <span style={{ height: `${Math.max(4, (d.queries / max) * 100)}%` }} />
              <small>{d.day.slice(8, 10)}</small>
            </div>
          ))}
        </div>
      )}
      <label className="check">
        <input type="checkbox" checked={alert} disabled={busy} onChange={(e) => onToggle(e.target.checked)} />
        Me avisar quando o consumo passar de {usage.alert_percent.toLocaleString('pt-BR')}% do teto e quando o teto for atingido
      </label>
      <p className="muted small">O aviso vai pelos canais marcados acima, uma vez por mês em cada nível. O teto é a variável IGNAV_MONTHLY_BUDGET_USD no Dokploy.</p>
    </section>
  )
}

function PlanCard() {
  const [params, setParams] = useSearchParams()
  const { sub, sync, open } = useBilling()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    const result = params.get('assinatura')
    const sessionId = params.get('session_id')
    if (!result) return
    params.delete('assinatura'); params.delete('session_id'); setParams(params, { replace: true })
    if (result === 'cancelada') { setMsg({ ok: false, text: 'Assinatura não concluída. Nada foi cobrado.' }); return }
    if (result === 'portal') { sync(); return }
    // Volta do Checkout: confirma direto no Stripe, sem esperar o webhook.
    setMsg({ ok: true, text: 'Confirmando seu pagamento…' })
    let tries = 0
    let timer: number | undefined
    const check = async () => {
      const s = await sync(sessionId)
      if (s?.plan === 'pro') setMsg({ ok: true, text: 'Assinatura confirmada! Seu plano Pro já está ativo.' })
      else if (tries++ < 5) timer = window.setTimeout(check, 3000)
      else setMsg({ ok: false, text: 'O pagamento ainda não foi confirmado pelo Stripe. Recarregue a página em alguns instantes.' })
    }
    check()
    return () => window.clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function go(what: 'checkout' | 'portal') {
    setBusy(true); setMsg(null)
    const err = await open(what)
    if (err) { setMsg({ ok: false, text: err }); setBusy(false) }
  }

  if (!sub || (!sub.enabled && !sub.has_customer)) return null
  const pro = sub.plan === 'pro'
  const { access } = sub
  const end = sub.current_period_end ? formatDateTime(sub.current_period_end).split(' ')[0].replace(',', '') : null
  const trialEnd = access.trial_ends_at ? formatDateTime(access.trial_ends_at).split(' ')[0].replace(',', '') : null

  return (
    <section className="card profile-section">
      <h2>Plano</h2>
      {msg && <p className={`notice ${msg.ok ? 'notice-ok' : ''}`} role={msg.ok ? 'status' : 'alert'}>{msg.text}</p>}
      {pro ? (
        <>
          <p><strong>Pro · {sub.status_label ?? 'Ativa'}</strong>: até {sub.max_active} radares ativos.</p>
          {end && <p className="muted small">{sub.cancel_at_period_end
            ? `Cancelada: o Pro vale até ${end}. Depois disso o app pede uma nova assinatura.`
            : `Renova em ${end}.`}</p>}
          {sub.status === 'past_due' && <p className="muted small">Não conseguimos cobrar o cartão. Atualize a forma de pagamento para não perder o acesso.</p>}
        </>
      ) : access.state === 'trial' ? (
        <>
          <p><strong>Teste grátis</strong>: {access.trial_days_left === 1 ? 'falta 1 dia' : `faltam ${access.trial_days_left} dias`}{trialEnd ? ` (até ${trialEnd})` : ''}, com até {sub.max_active} radares ativos.</p>
          <p className="muted small">Depois do teste, o Pro libera até {sub.pro_max_active} radares. Pagamento seguro pelo Stripe; cancele quando quiser.</p>
        </>
      ) : access.state === 'expired' ? (
        <p><strong>Teste encerrado</strong>{trialEnd ? ` em ${trialEnd}` : ''}. Assine para voltar a usar os radares.</p>
      ) : (
        <p>Até {sub.max_active} radares ativos.</p>
      )}
      <div className="radar-actions">
        {!pro && sub.enabled && <button type="button" className="btn btn-primary" disabled={busy} onClick={() => go('checkout')}>Assinar o Pro</button>}
        {sub.has_customer && (pro || sub.status) && <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => go('portal')}>Gerenciar assinatura</button>}
      </div>
    </section>
  )
}

function DangerZone() {
  const { logout } = useAuth()
  const [open, setOpen] = useState(false)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  async function remove() {
    setBusy(true); setErr(null)
    try {
      await api.delWithBody('/v1/me', { confirm: typed.trim().toUpperCase() })
      logout()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Não foi possível excluir a conta.')
      setBusy(false)
    }
  }

  return (
    <section className="card profile-section danger">
      <h2>Excluir conta</h2>
      <p className="muted small">Apaga seus dados pessoais, radares e avisos. Os preços que seus radares coletaram continuam no histórico, sem nenhum vínculo com você. Não dá para desfazer.</p>
      {!open ? (
        <div><button type="button" className="btn btn-secondary btn-sm" onClick={() => setOpen(true)}>Quero excluir minha conta</button></div>
      ) : (
        <div className="field">
          <label htmlFor="confirm-delete">Digite EXCLUIR para confirmar</label>
          <input id="confirm-delete" value={typed} autoComplete="off" onChange={(e) => setTyped(e.target.value)} />
          {err && <p className="field-error">{err}</p>}
          <div className="radar-actions">
            <button type="button" className="btn btn-primary btn-sm" disabled={busy || typed.trim().toUpperCase() !== 'EXCLUIR'} onClick={remove}>Excluir definitivamente</button>
            <button type="button" className="btn btn-link btn-sm" onClick={() => { setOpen(false); setTyped('') }}>Cancelar</button>
          </div>
        </div>
      )}
    </section>
  )
}

export default function Profile() {
  const [data, setData] = useState<Preferences | null>(null)
  const [usage, setUsage] = useState<Usage | null>(null)
  const [name, setName] = useState('')
  const [email, setEmail] = useState(true)
  const [whatsapp, setWhatsapp] = useState(false)
  const [everyRun, setEveryRun] = useState(false)
  const [phone, setPhone] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  function apply(d: Preferences) {
    setData(d)
    setName(d.profile.name ?? '')
    setEmail(d.preferences.notify_email)
    setWhatsapp(d.preferences.notify_whatsapp)
    setEveryRun(d.preferences.notify_whatsapp_every_run)
    setPhone(formatPhone(d.preferences.whatsapp_phone))
  }

  useEffect(() => {
    api.get<Preferences>('/v1/me/preferences').then((d) => {
      apply(d)
      if (d.profile.is_admin) api.get<{ usage: Usage }>('/v1/me/usage').then((u) => setUsage(u.usage)).catch(() => {})
    }).catch((e) => setMessage({ ok: false, text: e instanceof ApiError ? e.message : 'Erro ao carregar.' }))
  }, [])

  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setErrors({}); setMessage(null)
    try {
      apply(await api.patch<Preferences>('/v1/me/preferences', {
        name, notify_email: email, notify_whatsapp: whatsapp, notify_whatsapp_every_run: everyRun, whatsapp_phone: phone,
      }))
      setMessage({ ok: true, text: 'Perfil salvo.' })
    } catch (err) {
      if (err instanceof ApiError) { setErrors(err.fields ?? {}); setMessage({ ok: false, text: err.message }) }
    } finally { setBusy(false) }
  }

  async function toggleSystemAlerts(value: boolean) {
    setBusy(true); setMessage(null)
    try {
      apply(await api.patch<Preferences>('/v1/me/preferences', { notify_system_alerts: value }))
      setMessage({ ok: true, text: value ? 'Você vai receber os alertas de falhas.' : 'Alertas de falhas desligados.' })
    } catch (err) {
      setMessage({ ok: false, text: err instanceof ApiError ? err.message : 'Não foi possível salvar.' })
    } finally { setBusy(false) }
  }

  async function toggleBudgetAlert(value: boolean) {
    setBusy(true); setMessage(null)
    try {
      apply(await api.patch<Preferences>('/v1/me/preferences', { notify_budget_alert: value }))
      setMessage({ ok: true, text: value ? 'Você será avisado sobre o consumo da Ignav.' : 'Aviso de consumo desligado.' })
    } catch (err) {
      setMessage({ ok: false, text: err instanceof ApiError ? err.message : 'Não foi possível salvar.' })
    } finally { setBusy(false) }
  }

  async function test(channel: 'email' | 'whatsapp') {
    setBusy(true); setMessage(null)
    try {
      await api.post('/v1/me/notifications/test', { channel })
      setMessage({ ok: true, text: channel === 'email' ? `E-mail de teste enviado para ${data?.preferences.email}.` : 'Mensagem de teste enviada no WhatsApp.' })
    } catch (err) {
      setMessage({ ok: false, text: err instanceof ApiError ? err.message : 'Falha ao enviar o teste.' })
    } finally { setBusy(false) }
  }

  if (!data) return message ? <p className="notice" role="alert">{message.text}</p> : <p className="muted" role="status">Carregando…</p>
  const { available } = data

  return (
    <section className="profile">
      <div className="page-head"><h1>Meu perfil</h1></div>
      {message && <p className={`notice ${message.ok ? 'notice-ok' : ''}`} role={message.ok ? 'status' : 'alert'}>{message.text}</p>}

      <PlanCard />

      <form className="card radar-form profile-section" onSubmit={save}>
        <h2>Dados</h2>
        <div className="field">
          <label htmlFor="name">Nome</label>
          <input id="name" value={name} maxLength={200} onChange={(e) => setName(e.target.value)} aria-invalid={Boolean(errors.name)} />
          {errors.name && <p className="field-error">{errors.name}</p>}
        </div>
        <div className="field">
          <label htmlFor="email">E-mail</label>
          <input id="email" value={data.profile.email} readOnly disabled />
          <p className="muted small">É o e-mail da sua conta Google.</p>
        </div>

        <h2>Avisos de ofertas</h2>
        <p className="muted small">Quando um radar encontra uma oferta, enviamos uma mensagem com até 3 opções. A mesma oferta só é avisada de novo se o preço cair 5% ou mais.</p>
        <div className="field">
          <label className="check">
            <input type="checkbox" checked={email} onChange={(e) => setEmail(e.target.checked)} />
            Receber por e-mail
          </label>
          {!available.email && <p className="muted small">O envio de e-mail ainda não está configurado no servidor.</p>}
        </div>
        <div className="field">
          <label className="check">
            <input type="checkbox" checked={whatsapp} onChange={(e) => setWhatsapp(e.target.checked)} />
            Receber no WhatsApp
          </label>
          {!available.whatsapp && <p className="muted small">O WhatsApp ainda não está configurado no servidor.</p>}
        </div>
        <div className="field">
          <label className="check">
            <input type="checkbox" checked={everyRun} onChange={(e) => setEveryRun(e.target.checked)} />
            Mandar no WhatsApp o preço de cada consulta, mesmo sem oferta
          </label>
          <p className="muted small">Depois de cada consulta, você recebe o menor preço de cada data pesquisada. Quando há oferta, vai só a mensagem da oferta.</p>
        </div>
        <div className="field">
          <label htmlFor="phone">Número do WhatsApp</label>
          <input id="phone" inputMode="tel" autoComplete="tel" placeholder="(11) 98765-4321" value={phone}
            onChange={(e) => setPhone(e.target.value)} aria-invalid={Boolean(errors.whatsapp_phone)} />
          <p className="muted small">Números do Brasil só com DDD. De outro país, comece com + e o código.</p>
          {errors.whatsapp_phone && <p className="field-error">{errors.whatsapp_phone}</p>}
        </div>
        <div className="radar-actions">
          <button type="submit" className="btn btn-primary" disabled={busy}>Salvar</button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy || !available.email} onClick={() => test('email')}>Testar e-mail</button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy || !available.whatsapp || !data.preferences.whatsapp_phone} onClick={() => test('whatsapp')}>Testar WhatsApp</button>
        </div>
      </form>

      {usage && <UsageCard usage={usage} alert={data.preferences.notify_budget_alert} onToggle={toggleBudgetAlert} busy={busy} />}

      {data.profile.is_admin && (
        <section className="card profile-section">
          <h2>Alertas de falhas</h2>
          <label className="check">
            <input type="checkbox" checked={data.preferences.notify_system_alerts} disabled={busy} onChange={(e) => toggleSystemAlerts(e.target.checked)} />
            Me avisar quando consultas, avisos, backups ou a API falharem
          </label>
          <p className="muted small">Vai pelos canais marcados acima, juntando os erros num único alerta (no máximo um por hora).</p>
          <div><Link to="/admin" className="btn btn-secondary btn-sm">Abrir Saúde do sistema</Link></div>
        </section>
      )}

      <DangerZone />
    </section>
  )
}
