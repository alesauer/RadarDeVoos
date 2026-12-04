import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api'
import { formatDateTime } from '../../format'
import AdminNav from './AdminNav'
import { channelLabel, notificationStatus } from './util'

type Stats = { sent_30d?: number; failed_30d?: number; skipped_30d?: number; pending?: number; last_at?: string | null }

type Rule = {
  id: number
  name: string
  trigger: string
  enabled: boolean
  delay_hours: number
  repeat_every_hours: number | null
  max_sends: number
  max_age_hours: number | null
  channel: string
  send_hour_start: number
  send_hour_end: number
  template_id: number | null
  is_system: boolean
  updated_at: string | null
  updated_by: string | null
  last_run_at: string | null
  stats: Stats
}

type Template = { id: number; name: string; subject: string; body: string; updated_at: string | null; updated_by: string | null; in_use: number }
type Trigger = { label: string; help: string; delay_label: string }
type Variable = { key: string; label: string; example: string }

type Payload = {
  rules: Rule[]
  templates: Template[]
  triggers: Record<string, Trigger>
  channels: Record<string, string>
  variables: Variable[]
  min_gap_hours: number
  billing_enabled: boolean
}

type Preview = {
  count: number
  waiting: number
  in_window: boolean
  users: { id: number; name: string | null; email: string; channels: string[]; send_number: number; reason: string | null }[]
  sample: { user: string; subject: string; text: string }
}

type Send = {
  id: number
  user_id: number
  user_email: string
  user_name: string | null
  rule_name: string | null
  channel: string
  status: string
  subject: string | null
  error: string | null
  recipient: string
  created_at: string
  sent_at: string | null
}

type Msg = { ok: boolean; text: string } | null

function errText(e: unknown, fallback = 'Não foi possível concluir.') {
  return e instanceof ApiError ? e.message : fallback
}

function hours(h: number | null) {
  if (h == null) return '—'
  if (h % 24 === 0 && h >= 24) return `${h / 24} dia${h / 24 > 1 ? 's' : ''}`
  return `${h}h`
}

function renderVars(text: string, vars: Variable[]) {
  const map = Object.fromEntries(vars.map((v) => [v.key, v.example]))
  return text.replace(/\{([a-z_]+)\}/g, (m, k) => (k in map ? map[k] : m))
}

function ruleSummary(r: Rule, d: Payload) {
  const t = d.triggers[r.trigger]
  const parts: string[] = []
  if (r.trigger === 'no_radar') parts.push(`${hours(r.delay_hours)} após o cadastro sem radar`)
  else if (r.trigger === 'inactive') parts.push(`após ${hours(r.delay_hours)} sem abrir o app`)
  else if (r.trigger === 'no_active_radar') parts.push(`após ${hours(r.delay_hours)} com todos os radares pausados`)
  else if (r.trigger === 'trial_ending') parts.push(`${hours(r.delay_hours)} antes do fim do teste`)
  else parts.push(t?.label ?? r.trigger)
  if (r.trigger !== 'trial_expired') {
    parts.push(r.repeat_every_hours && r.max_sends > 1 ? `repete a cada ${hours(r.repeat_every_hours)}, até ${r.max_sends}×` : 'uma vez')
  }
  parts.push(d.channels[r.channel] ?? r.channel)
  parts.push(r.send_hour_start <= 0 && r.send_hour_end >= 24 ? 'a qualquer hora' : `das ${r.send_hour_start}h às ${r.send_hour_end}h`)
  return parts.join(' · ')
}

const EMPTY_RULE = {
  name: '', trigger: 'no_radar', enabled: false, delay_hours: '24', repeat_every_hours: '', max_sends: '1',
  max_age_hours: '72', channel: 'whatsapp_or_email', send_hour_start: '9', send_hour_end: '21', template_id: '',
}
type RuleDraft = typeof EMPTY_RULE

function toDraft(r: Rule): RuleDraft {
  return {
    name: r.name, trigger: r.trigger, enabled: r.enabled, delay_hours: String(r.delay_hours),
    repeat_every_hours: r.repeat_every_hours == null ? '' : String(r.repeat_every_hours), max_sends: String(r.max_sends),
    max_age_hours: r.max_age_hours == null ? '' : String(r.max_age_hours), channel: r.channel,
    send_hour_start: String(r.send_hour_start), send_hour_end: String(r.send_hour_end),
    template_id: r.template_id == null ? '' : String(r.template_id),
  }
}

function RuleForm({ data, rule, onSaved, onCancel }: { data: Payload; rule: Rule | null; onSaved: (m: string) => void; onCancel: () => void }) {
  const [draft, setDraft] = useState<RuleDraft>(rule ? toDraft(rule) : { ...EMPTY_RULE, template_id: String(data.templates[0]?.id ?? '') })
  const [fields, setFields] = useState<Record<string, string>>({})
  const [msg, setMsg] = useState<Msg>(null)
  const [busy, setBusy] = useState(false)
  const set = (k: keyof RuleDraft, v: string | boolean) => setDraft({ ...draft, [k]: v })
  const system = rule?.is_system ?? false
  const trig = data.triggers[draft.trigger]
  const tpl = data.templates.find((t) => String(t.id) === draft.template_id)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true); setMsg(null); setFields({})
    const body = { ...draft }
    try {
      if (rule) await api.patch(`/v1/admin/engagement/rules/${rule.id}`, body)
      else await api.post('/v1/admin/engagement/rules', body)
      onSaved(rule ? 'Regra salva.' : 'Regra criada.')
    } catch (err) {
      if (err instanceof ApiError && err.fields) setFields(err.fields)
      setMsg({ ok: false, text: errText(err) })
    } finally {
      setBusy(false)
    }
  }

  const num = (k: keyof RuleDraft, label: string, help?: string, placeholder?: string) => (
    <div className="field">
      <label htmlFor={`r-${k}`}>{label}</label>
      <input id={`r-${k}`} inputMode="numeric" value={String(draft[k])} placeholder={placeholder}
        aria-invalid={Boolean(fields[k])} onChange={(e) => set(k, e.target.value)} />
      {help && <span className="small muted">{help}</span>}
      {fields[k] && <p className="field-error">{fields[k]}</p>}
    </div>
  )

  return (
    <form className="radar-form card" onSubmit={submit}>
      <h2>{rule ? 'Editar regra' : 'Nova regra'}</h2>
      {msg && <p className="notice" role="alert">{msg.text}</p>}
      <div className="field">
        <label htmlFor="r-name">Nome</label>
        <input id="r-name" value={draft.name} aria-invalid={Boolean(fields.name)} onChange={(e) => set('name', e.target.value)} />
        {fields.name && <p className="field-error">{fields.name}</p>}
      </div>
      <div className="field">
        <label htmlFor="r-trigger">Gatilho</label>
        <select id="r-trigger" value={draft.trigger} disabled={system} onChange={(e) => set('trigger', e.target.value)}>
          {Object.entries(data.triggers).filter(([k]) => k !== 'trial_expired' || system).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}
        </select>
        {trig && <span className="small muted">{trig.help}</span>}
        {fields.trigger && <p className="field-error">{fields.trigger}</p>}
      </div>
      {!system && (
        <div className="grid-2">
          {num('delay_hours', trig?.delay_label || 'Prazo (horas)', `${hours(Number(draft.delay_hours) || 0)}`)}
          {num('max_age_hours', 'Não enviar se passou do prazo há mais de (horas)', 'Evita mandar para contas antigas. Vazio = sem limite.', 'sem limite')}
          {num('repeat_every_hours', 'Repetir a cada (horas)', 'Enquanto a situação continuar. Vazio = não repete.', 'não repete')}
          {num('max_sends', 'Máximo de envios por pessoa', 'Quando a pessoa volta ao app, a contagem recomeça.')}
        </div>
      )}
      {system && num('max_age_hours', 'Não enviar se o teste acabou há mais de (horas)', 'Vazio = sem limite.', 'sem limite')}
      <div className="field">
        <label htmlFor="r-channel">Canal</label>
        <select id="r-channel" value={draft.channel} onChange={(e) => set('channel', e.target.value)}>
          {Object.entries(data.channels).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <span className="small muted">O WhatsApp só sai para quem cadastrou o número no perfil.</span>
      </div>
      <div className="grid-2">
        {num('send_hour_start', 'Enviar a partir das (hora)', 'Horário de Brasília. 0 a 24 = qualquer hora.')}
        {num('send_hour_end', 'Até as (hora)')}
      </div>
      <div className="field">
        <label htmlFor="r-template">Mensagem (template)</label>
        <select id="r-template" value={draft.template_id} aria-invalid={Boolean(fields.template_id)} onChange={(e) => set('template_id', e.target.value)}>
          <option value="">Escolha…</option>
          {data.templates.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
        {fields.template_id && <p className="field-error">{fields.template_id}</p>}
      </div>
      {tpl && (
        <div className="msg-preview">
          <strong>{renderVars(tpl.subject, data.variables)}</strong>
          <p>{renderVars(tpl.body, data.variables)}</p>
          <span className="small muted">Prévia com os seus dados.</span>
        </div>
      )}
      <label className="check">
        <input type="checkbox" checked={Boolean(draft.enabled)} onChange={(e) => set('enabled', e.target.checked)} />
        Regra ligada
      </label>
      <div className="form-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>{rule ? 'Salvar regra' : 'Criar regra'}</button>
        <button type="button" className="btn" onClick={onCancel} disabled={busy}>Cancelar</button>
      </div>
    </form>
  )
}

function TemplateForm({ data, tpl, onSaved, onCancel }: { data: Payload; tpl: Template | null; onSaved: (m: string) => void; onCancel: () => void }) {
  const [draft, setDraft] = useState({ name: tpl?.name ?? '', subject: tpl?.subject ?? '', body: tpl?.body ?? '' })
  const [fields, setFields] = useState<Record<string, string>>({})
  const [msg, setMsg] = useState<Msg>(null)
  const [busy, setBusy] = useState(false)
  const bodyRef = useRef<HTMLTextAreaElement>(null)

  function insert(key: string) {
    const el = bodyRef.current
    const token = `{${key}}`
    if (!el) { setDraft({ ...draft, body: draft.body + token }); return }
    const start = el.selectionStart ?? draft.body.length
    const end = el.selectionEnd ?? start
    const body = draft.body.slice(0, start) + token + draft.body.slice(end)
    setDraft({ ...draft, body })
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(start + token.length, start + token.length) })
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true); setMsg(null); setFields({})
    try {
      if (tpl) await api.patch(`/v1/admin/engagement/templates/${tpl.id}`, draft)
      else await api.post('/v1/admin/engagement/templates', draft)
      onSaved(tpl ? 'Template salvo.' : 'Template criado.')
    } catch (err) {
      if (err instanceof ApiError && err.fields) setFields(err.fields)
      setMsg({ ok: false, text: errText(err) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="radar-form card" onSubmit={submit}>
      <h2>{tpl ? 'Editar template' : 'Novo template'}</h2>
      {msg && <p className="notice" role="alert">{msg.text}</p>}
      <div className="field">
        <label htmlFor="t-name">Nome (só para você)</label>
        <input id="t-name" value={draft.name} aria-invalid={Boolean(fields.name)} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
        {fields.name && <p className="field-error">{fields.name}</p>}
      </div>
      <div className="field">
        <label htmlFor="t-subject">Assunto (e-mail) / título em negrito (WhatsApp)</label>
        <input id="t-subject" value={draft.subject} aria-invalid={Boolean(fields.subject)} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} />
        {fields.subject && <p className="field-error">{fields.subject}</p>}
      </div>
      <div className="field">
        <label htmlFor="t-body">Mensagem</label>
        <textarea id="t-body" ref={bodyRef} className="textarea" rows={9} value={draft.body} aria-invalid={Boolean(fields.body)}
          onChange={(e) => setDraft({ ...draft, body: e.target.value })} />
        {fields.body && <p className="field-error">{fields.body}</p>}
        <span className="small muted">Toque numa variável para inseri-la no texto:</span>
        <div className="var-chips">
          {data.variables.map((v) => (
            <button key={v.key} type="button" className="btn btn-sm" title={`${v.label} (ex.: ${v.example})`} onClick={() => insert(v.key)}>{`{${v.key}}`}</button>
          ))}
        </div>
      </div>
      <div className="msg-preview">
        <strong>{renderVars(draft.subject, data.variables)}</strong>
        <p>{renderVars(draft.body, data.variables)}</p>
        <span className="small muted">Prévia com os seus dados.</span>
      </div>
      <div className="form-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>{tpl ? 'Salvar template' : 'Criar template'}</button>
        <button type="button" className="btn" onClick={onCancel} disabled={busy}>Cancelar</button>
      </div>
    </form>
  )
}

function Sends({ rules }: { rules: Rule[] }) {
  const [ruleId, setRuleId] = useState('')
  const [sends, setSends] = useState<Send[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    const q = new URLSearchParams({ limit: '200' })
    if (ruleId) q.set('rule_id', ruleId)
    api.get<{ sends: Send[] }>(`/v1/admin/engagement/sends?${q}`)
      .then((d) => { setSends(d.sends); setError(null) })
      .catch((e) => setError(errText(e, 'Erro ao carregar.')))
  }, [ruleId])
  return (
    <>
      <div className="filters">
        <div className="field">
          <label htmlFor="s-rule">Regra</label>
          <select id="s-rule" value={ruleId} onChange={(e) => setRuleId(e.target.value)}>
            <option value="">Todas</option>
            {rules.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        </div>
      </div>
      {error && <p className="notice" role="alert">{error}</p>}
      {sends && sends.length === 0 && <p className="muted">Nenhuma mensagem enviada ainda.</p>}
      {sends && sends.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Quando</th><th>Pessoa</th><th>Regra</th><th>Canal</th><th>Situação</th></tr></thead>
            <tbody>
              {sends.map((s) => (
                <tr key={s.id}>
                  <td>{formatDateTime(s.created_at)}</td>
                  <td><Link to={`/admin/usuarios/${s.user_id}`}>{s.user_name ?? s.user_email}</Link><br /><small className="muted">{s.recipient}</small></td>
                  <td>{s.rule_name ?? '—'}</td>
                  <td>{channelLabel(s.channel)}</td>
                  <td>{notificationStatus(s.status)}{s.error ? <><br /><small className="muted">{s.error}</small></> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

export default function Notifications() {
  const [data, setData] = useState<Payload | null>(null)
  const [tab, setTab] = useState<'rules' | 'templates' | 'sends'>('rules')
  const [msg, setMsg] = useState<Msg>(null)
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState<number | 'new' | null>(null)
  const [editingTpl, setEditingTpl] = useState<number | 'new' | null>(null)
  const [preview, setPreview] = useState<{ id: number; data: Preview } | null>(null)

  const load = useCallback(() => {
    api.get<Payload>('/v1/admin/engagement')
      .then(setData)
      .catch((e) => setMsg({ ok: false, text: errText(e, 'Erro ao carregar.') }))
  }, [])
  useEffect(load, [load])

  async function act(fn: () => Promise<string>) {
    setBusy(true); setMsg(null)
    try {
      setMsg({ ok: true, text: await fn() })
      load()
    } catch (e) {
      setMsg({ ok: false, text: errText(e) })
    } finally {
      setBusy(false)
    }
  }

  const toggle = (r: Rule) => act(async () => {
    await api.patch(`/v1/admin/engagement/rules/${r.id}`, { enabled: !r.enabled })
    return r.enabled ? `“${r.name}” desligada.` : `“${r.name}” ligada. As mensagens saem na próxima rodada (a cada 15 min), dentro do horário de envio.`
  })
  const showPreview = (r: Rule) => act(async () => {
    const p = await api.get<Preview>(`/v1/admin/engagement/rules/${r.id}/preview`)
    setPreview({ id: r.id, data: p })
    return p.count ? `${p.count} pessoa(s) receberiam “${r.name}” agora.` : `Ninguém se encaixa em “${r.name}” agora.`
  })
  const test = (r: Rule) => act(async () => {
    const res = await api.post<{ sent: number; results: { channel: string; recipient: string; status: string; error: string | null }[] }>(`/v1/admin/engagement/rules/${r.id}/test`)
    const lines = res.results.map((x) => `${channelLabel(x.channel)} (${x.recipient}): ${notificationStatus(x.status)}${x.error ? ` (${x.error})` : ''}`)
    if (!res.sent) throw new ApiError(502, `Teste não entregue. ${lines.join(' · ')}`)
    return `Teste enviado para você. ${lines.join(' · ')}`
  })
  const runNow = (r: Rule) => {
    if (!window.confirm(`Enviar agora “${r.name}” para todos que se encaixam? (fora do horário de envio também)`)) return
    act(async () => {
      const res = await api.post<{ queued: number }>(`/v1/admin/engagement/rules/${r.id}/run`)
      return res.queued ? `${res.queued} mensagem(ns) na fila de envio.` : 'Ninguém para receber agora.'
    })
  }
  const remove = (r: Rule) => {
    if (!window.confirm(`Excluir a regra “${r.name}”? O histórico de envios fica.`)) return
    act(async () => { await api.del(`/v1/admin/engagement/rules/${r.id}`); return 'Regra excluída.' })
  }
  const removeTpl = (t: Template) => {
    if (!window.confirm(`Excluir o template “${t.name}”?`)) return
    act(async () => { await api.del(`/v1/admin/engagement/templates/${t.id}`); return 'Template excluído.' })
  }

  const saved = (m: string) => { setEditing(null); setEditingTpl(null); setMsg({ ok: true, text: m }); load() }

  return (
    <section className="profile">
      <AdminNav />
      <div className="page-head"><h1>Notificações</h1></div>
      <p className="small muted">
        Mensagens automáticas por WhatsApp e e-mail para trazer as pessoas de volta. Cada regra roda a cada 15 minutos,
        nunca manda a mesma mensagem duas vezes e respeita o horário de envio.
        {data ? ` Ninguém recebe mais de uma mensagem destas a cada ${data.min_gap_hours}h (mude em ` : ''}
        {data && <><Link to="/admin/configuracoes">Configurações</Link>).</>}
      </p>
      <div className="segmented" role="tablist">
        {([['rules', 'Regras'], ['templates', 'Templates'], ['sends', 'Envios']] as const).map(([k, label]) => (
          <label key={k} className={tab === k ? 'is-on' : ''}>
            <input type="radio" name="tab" checked={tab === k} onChange={() => setTab(k)} />{label}
          </label>
        ))}
      </div>
      {msg && <p className={`notice ${msg.ok ? 'notice-ok' : ''}`} role={msg.ok ? 'status' : 'alert'}>{msg.text}</p>}
      {!data && !msg && <p className="muted" role="status">Carregando…</p>}

      {data && tab === 'rules' && (
        <div className="rule-list">
          {editing === 'new' ? (
            <RuleForm data={data} rule={null} onSaved={saved} onCancel={() => setEditing(null)} />
          ) : (
            <div><button type="button" className="btn btn-primary" onClick={() => setEditing('new')}>Nova regra</button></div>
          )}
          {data.rules.map((r) => editing === r.id ? (
            <RuleForm key={r.id} data={data} rule={r} onSaved={saved} onCancel={() => setEditing(null)} />
          ) : (
            <article key={r.id} className="card rule-card">
              <div className="event-head">
                <h2>{r.name}</h2>
                <span className={`badge ${r.enabled ? 'badge-active' : 'badge-paused'}`}>{r.enabled ? 'Ligada' : 'Desligada'}</span>
              </div>
              <p className="small"><strong>{data.triggers[r.trigger]?.label}</strong> · {ruleSummary(r, data)}</p>
              <p className="small muted">
                Mensagem: {data.templates.find((t) => t.id === r.template_id)?.name ?? 'nenhuma'}
                {' · '}Enviadas em 30 dias: {r.stats.sent_30d ?? 0}
                {r.stats.failed_30d ? ` · falharam: ${r.stats.failed_30d}` : ''}
                {r.stats.skipped_30d ? ` · sem canal: ${r.stats.skipped_30d}` : ''}
                {r.stats.last_at ? ` · última: ${formatDateTime(r.stats.last_at)}` : ''}
              </p>
              {(r.trigger === 'trial_ending' || r.trigger === 'trial_expired') && !data.billing_enabled && (
                <p className="small muted">Só funciona com o Stripe configurado.</p>
              )}
              {preview?.id === r.id && (
                <div className="msg-preview">
                  <span className="small">
                    {preview.data.count} pessoa(s) agora{preview.data.waiting ? `, mais ${preview.data.waiting} aguardando o intervalo mínimo` : ''}
                    {!preview.data.in_window ? ' · fora do horário de envio, sai quando abrir a janela' : ''}
                  </span>
                  {preview.data.users.length > 0 && (
                    <ul className="small">
                      {preview.data.users.map((u) => (
                        <li key={u.id}>
                          <Link to={`/admin/usuarios/${u.id}`}>{u.name ?? u.email}</Link> · {u.channels.map(channelLabel).join(' + ')}
                          {u.send_number > 1 ? ` · ${u.send_number}º envio` : ''}{u.reason ? ` · ${u.reason}` : ''}
                        </li>
                      ))}
                    </ul>
                  )}
                  <span className="small muted">Exemplo ({preview.data.sample.user}):</span>
                  <strong>{preview.data.sample.subject}</strong>
                  <p>{preview.data.sample.text}</p>
                </div>
              )}
              <div className="row-actions">
                <button type="button" className="btn btn-sm" disabled={busy} onClick={() => toggle(r)}>{r.enabled ? 'Desligar' : 'Ligar'}</button>
                <button type="button" className="btn btn-sm" disabled={busy} onClick={() => setEditing(r.id)}>Editar</button>
                <button type="button" className="btn btn-sm" disabled={busy} onClick={() => (preview?.id === r.id ? setPreview(null) : showPreview(r))}>
                  {preview?.id === r.id ? 'Fechar prévia' : 'Quem recebe agora'}
                </button>
                <button type="button" className="btn btn-sm" disabled={busy} onClick={() => test(r)}>Enviar teste para mim</button>
                {r.enabled && <button type="button" className="btn btn-sm" disabled={busy} onClick={() => runNow(r)}>Enviar agora</button>}
                {!r.is_system && <button type="button" className="btn btn-link btn-sm" disabled={busy} onClick={() => remove(r)}>Excluir</button>}
              </div>
            </article>
          ))}
        </div>
      )}

      {data && tab === 'templates' && (
        <div className="rule-list">
          {editingTpl === 'new' ? (
            <TemplateForm data={data} tpl={null} onSaved={saved} onCancel={() => setEditingTpl(null)} />
          ) : (
            <div><button type="button" className="btn btn-primary" onClick={() => setEditingTpl('new')}>Novo template</button></div>
          )}
          {data.templates.map((t) => editingTpl === t.id ? (
            <TemplateForm key={t.id} data={data} tpl={t} onSaved={saved} onCancel={() => setEditingTpl(null)} />
          ) : (
            <article key={t.id} className="card rule-card">
              <div className="event-head">
                <h2>{t.name}</h2>
                <span className="small muted">{t.in_use ? `Usado em ${t.in_use} regra(s)` : 'Sem uso'}</span>
              </div>
              <div className="msg-preview">
                <strong>{t.subject}</strong>
                <p>{t.body}</p>
              </div>
              <div className="row-actions">
                <button type="button" className="btn btn-sm" disabled={busy} onClick={() => setEditingTpl(t.id)}>Editar</button>
                {!t.in_use && <button type="button" className="btn btn-link btn-sm" disabled={busy} onClick={() => removeTpl(t)}>Excluir</button>}
              </div>
            </article>
          ))}
        </div>
      )}

      {data && tab === 'sends' && <Sends rules={data.rules} />}
    </section>
  )
}
