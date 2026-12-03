import { useEffect, useState, type FormEvent } from 'react'
import { api, ApiError } from '../api'
import type { Preferences } from '../types'

function formatPhone(digits: string | null) {
  if (!digits) return ''
  const m = digits.match(/^55(\d{2})(\d{4,5})(\d{4})$/)
  return m ? `(${m[1]}) ${m[2]}-${m[3]}` : `+${digits}`
}

export default function Notifications() {
  const [data, setData] = useState<Preferences | null>(null)
  const [email, setEmail] = useState(true)
  const [whatsapp, setWhatsapp] = useState(false)
  const [phone, setPhone] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  function apply(d: Preferences) {
    setData(d)
    setEmail(d.preferences.notify_email)
    setWhatsapp(d.preferences.notify_whatsapp)
    setPhone(formatPhone(d.preferences.whatsapp_phone))
  }

  useEffect(() => {
    api.get<Preferences>('/v1/me/preferences').then(apply)
      .catch((e) => setMessage({ ok: false, text: e instanceof ApiError ? e.message : 'Erro ao carregar.' }))
  }, [])

  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true); setErrors({}); setMessage(null)
    try {
      apply(await api.patch<Preferences>('/v1/me/preferences', {
        notify_email: email, notify_whatsapp: whatsapp, whatsapp_phone: phone,
      }))
      setMessage({ ok: true, text: 'Preferências salvas.' })
    } catch (err) {
      if (err instanceof ApiError) { setErrors(err.fields ?? {}); setMessage({ ok: false, text: err.message }) }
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
    <section>
      <div className="page-head"><h1>Avisos</h1></div>
      <p className="muted" style={{ marginBottom: '1rem' }}>
        Quando um radar encontra uma oferta, enviamos uma mensagem com até 3 opções. A mesma oferta só é avisada de novo se o preço cair 5% ou mais.
      </p>
      {message && <p className={`notice ${message.ok ? 'notice-ok' : ''}`} role={message.ok ? 'status' : 'alert'}>{message.text}</p>}
      <form className="card radar-form" onSubmit={save}>
        <div className="field">
          <label className="check">
            <input type="checkbox" checked={email} onChange={(e) => setEmail(e.target.checked)} />
            Receber por e-mail ({data.preferences.email})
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
    </section>
  )
}
