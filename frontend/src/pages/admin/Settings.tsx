import { useEffect, useState } from 'react'
import { api, ApiError } from '../../api'
import { formatDateTime } from '../../format'
import AdminNav from './AdminNav'
import type { Setting } from './types'

function show(value: unknown, type: Setting['type']) {
  if (type === 'bool') return value ? 'Sim' : 'Não'
  if (Array.isArray(value)) return value.join(', ')
  return value == null ? '—' : String(value)
}

function toInput(value: unknown, type: Setting['type']): string | boolean {
  if (type === 'bool') return Boolean(value)
  if (Array.isArray(value)) return value.join(', ')
  return value == null ? '' : String(value)
}

export default function Settings() {
  const [settings, setSettings] = useState<Setting[] | null>(null)
  const [draft, setDraft] = useState<Record<string, string | boolean>>({})
  const [fields, setFields] = useState<Record<string, string>>({})
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  function fill(list: Setting[]) {
    setSettings(list)
    setDraft(Object.fromEntries(list.map((s) => [s.key, toInput(s.value, s.type)])))
  }

  useEffect(() => {
    api.get<{ settings: Setting[] }>('/v1/admin/settings')
      .then((d) => fill(d.settings))
      .catch((e) => setMessage({ ok: false, text: e instanceof ApiError ? e.message : 'Erro ao carregar.' }))
  }, [])

  async function save(body: Record<string, unknown>, ok: string) {
    setBusy(true); setMessage(null); setFields({})
    try {
      const r = await api.patch<{ settings: Setting[]; changed: string[] }>('/v1/admin/settings', body)
      fill(r.settings)
      setMessage({ ok: true, text: r.changed.length ? ok : 'Nada mudou.' })
    } catch (e) {
      if (e instanceof ApiError && e.fields) setFields(e.fields)
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : 'Não foi possível salvar.' })
    } finally {
      setBusy(false)
    }
  }

  function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!settings) return
    const changed: Record<string, unknown> = {}
    for (const s of settings) {
      if (draft[s.key] !== toInput(s.value, s.type)) changed[s.key] = draft[s.key]
    }
    save(changed, 'Configurações salvas. Valem em até 30 segundos para o worker e a API.')
  }

  const groups = settings ? [...new Set(settings.map((s) => s.group))] : []

  return (
    <section className="profile">
      <AdminNav />
      <div className="page-head"><h1>Configurações</h1></div>
      <p className="small muted">Estes valores substituem os do Dokploy sem precisar de novo deploy. “Voltar ao padrão” usa de novo o valor do ambiente.</p>
      {message && <p className={`notice ${message.ok ? 'notice-ok' : ''}`} role={message.ok ? 'status' : 'alert'}>{message.text}</p>}
      {!settings && !message && <p className="muted" role="status">Carregando…</p>}
      {settings && (
        <form className="radar-form" onSubmit={submit}>
          {groups.map((g) => (
            <fieldset key={g} className="card">
              <legend>{g}</legend>
              {settings.filter((s) => s.group === g).map((s) => (
                <div key={s.key} className="field setting">
                  {s.type === 'bool' ? (
                    <label className="check">
                      <input type="checkbox" checked={Boolean(draft[s.key])} onChange={(e) => setDraft({ ...draft, [s.key]: e.target.checked })} />
                      {s.label}
                    </label>
                  ) : (
                    <>
                      <label htmlFor={`s-${s.key}`}>{s.label}</label>
                      <input id={`s-${s.key}`} inputMode={s.type === 'int_list' ? 'text' : 'decimal'} aria-invalid={Boolean(fields[s.key])}
                        value={String(draft[s.key] ?? '')} onChange={(e) => setDraft({ ...draft, [s.key]: e.target.value })} />
                    </>
                  )}
                  <span className="small muted">
                    {s.help}{s.min != null && s.type !== 'bool' ? ` (de ${s.min} a ${s.max})` : ''}
                  </span>
                  {s.overridden ? (
                    <span className="small">
                      Alterado {s.updated_by ? `por ${s.updated_by}` : ''} {s.updated_at ? `em ${formatDateTime(s.updated_at)}` : ''} · padrão do ambiente: {show(s.env_value, s.type)} ·{' '}
                      <button type="button" className="btn btn-link btn-sm" disabled={busy} onClick={() => save({ [s.key]: null }, 'Voltou ao padrão do ambiente.')}>Voltar ao padrão</button>
                    </span>
                  ) : <span className="small muted">Usando o valor do ambiente.</span>}
                  {fields[s.key] && <p className="field-error">{fields[s.key]}</p>}
                </div>
              ))}
            </fieldset>
          ))}
          <div className="form-actions">
            <button type="submit" className="btn btn-primary" disabled={busy}>Salvar configurações</button>
          </div>
        </form>
      )}
    </section>
  )
}
