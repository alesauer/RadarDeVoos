import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError } from '../api'
import AirportInput from '../components/AirportInput'
import { countCombinations } from '../format'
import type { Radar, RadarLimits, TripType } from '../types'

type Form = {
  name: string
  origin: string
  destination: string
  trip_type: TripType
  departure_start: string
  departure_end: string
  return_start: string
  return_end: string
  adults: number
  children: number
  infants_on_lap: number
  cabin_class: string
  max_stops: string
  checked_bag: boolean
  max_price: string
  discount_percent: string
  frequency_hours: number
  activate: boolean
}

const EMPTY: Form = {
  name: '', origin: '', destination: '', trip_type: 'round_trip',
  departure_start: '', departure_end: '', return_start: '', return_end: '',
  adults: 1, children: 0, infants_on_lap: 0, cabin_class: 'economy', max_stops: '', checked_bag: false,
  max_price: '', discount_percent: '', frequency_hours: 12, activate: true,
}

const CABINS: Record<string, string> = {
  economy: 'Econômica', premium_economy: 'Premium economy', business: 'Executiva', first: 'Primeira classe',
}

function fromRadar(r: Radar): Form {
  return {
    name: r.name ?? '', origin: r.origin, destination: r.destination, trip_type: r.trip_type,
    departure_start: r.departure_start, departure_end: r.departure_end === r.departure_start ? '' : r.departure_end,
    return_start: r.return_start ?? '', return_end: r.return_end && r.return_end !== r.return_start ? r.return_end : '',
    adults: r.adults, children: r.children, infants_on_lap: r.infants_on_lap, cabin_class: r.cabin_class,
    max_stops: r.max_stops == null ? '' : String(r.max_stops), checked_bag: r.checked_bag,
    max_price: r.max_price == null ? '' : String(r.max_price),
    discount_percent: r.discount_percent == null ? '' : String(r.discount_percent),
    frequency_hours: r.frequency_hours, activate: r.status === 'active',
  }
}

export default function RadarForm() {
  const { id } = useParams()
  const editing = Boolean(id)
  const navigate = useNavigate()
  const [form, setForm] = useState<Form>(EMPTY)
  const [limits, setLimits] = useState<RadarLimits | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [message, setMessage] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const jobs: Promise<unknown>[] = [
      api.get<RadarLimits>('/v1/radars/limits').then((l) => {
        setLimits(l)
        if (!editing) setForm((f) => ({ ...f, frequency_hours: l.default_frequency_hours }))
      }),
    ]
    if (id) jobs.push(api.get<{ radar: Radar }>(`/v1/radars/${id}`).then((r) => setForm(fromRadar(r.radar))))
    Promise.all(jobs)
      .catch((e) => setMessage(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
      .finally(() => setLoading(false))
  }, [id, editing])

  const set = <K extends keyof Form>(key: K, value: Form[K]) => {
    setForm((f) => ({ ...f, [key]: value }))
    // O erro do campo some assim que a pessoa mexe nele.
    const related: Record<string, string[]> = {
      max_price: ['max_price', 'price'], discount_percent: ['discount_percent', 'price'],
      departure_start: ['departure_start', 'dates'], departure_end: ['departure_end', 'dates'],
      return_start: ['return_start', 'dates'], return_end: ['return_end', 'dates'],
    }
    const keys = related[key as string] ?? [key as string]
    setErrors((e) => (keys.some((k) => k in e) ? Object.fromEntries(Object.entries(e).filter(([k]) => !keys.includes(k))) : e))
  }

  const combos = countCombinations(form.trip_type, form.departure_start, form.departure_end, form.return_start, form.return_end)
  const maxCombos = limits?.max_date_combinations ?? 7
  const err = (field: string) => errors[field]

  async function submit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setErrors({})
    setMessage(null)
    const body = {
      name: form.name,
      origin: form.origin,
      destination: form.destination,
      trip_type: form.trip_type,
      departure_start: form.departure_start,
      departure_end: form.departure_end || form.departure_start,
      return_start: form.trip_type === 'round_trip' ? form.return_start : null,
      return_end: form.trip_type === 'round_trip' ? form.return_end || form.return_start : null,
      adults: form.adults,
      children: form.children,
      infants_on_lap: form.infants_on_lap,
      cabin_class: form.cabin_class,
      max_stops: form.max_stops === '' ? null : Number(form.max_stops),
      checked_bag: form.checked_bag,
      max_price: form.max_price === '' ? null : Number(form.max_price.replace(/\./g, '').replace(',', '.')),
      discount_percent: form.discount_percent === '' ? null : Number(form.discount_percent),
      frequency_hours: form.frequency_hours,
      ...(editing ? {} : { status: form.activate ? 'active' : 'paused' }),
    }
    try {
      if (editing) await api.patch(`/v1/radars/${id}`, body)
      else await api.post('/v1/radars', body)
      navigate('/', { state: { flash: editing ? 'Radar atualizado.' : 'Radar criado.' } })
    } catch (ex) {
      if (ex instanceof ApiError) {
        setErrors(ex.fields ?? {})
        setMessage(ex.message)
      } else {
        setMessage('Não foi possível salvar. Tente de novo.')
      }
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <p className="muted" role="status">Carregando…</p>

  const today = limits?.today

  return (
    <section>
      <div className="page-head">
        <h1>{editing ? 'Editar radar' : 'Novo radar'}</h1>
        <Link to="/" className="btn btn-link">Voltar</Link>
      </div>
      {message && <p className="notice" role="alert">{message}</p>}

      <form className="radar-form" onSubmit={submit} noValidate>
        <fieldset className="card">
          <legend>Rota</legend>
          <div className="segmented" role="radiogroup" aria-label="Tipo de viagem">
            {(['round_trip', 'one_way'] as const).map((t) => (
              <label key={t} className={form.trip_type === t ? 'is-on' : ''}>
                <input type="radio" name="trip_type" value={t} checked={form.trip_type === t} onChange={() => set('trip_type', t)} />
                {t === 'round_trip' ? 'Ida e volta' : 'Só ida'}
              </label>
            ))}
          </div>
          <div className="grid-2">
            <AirportInput label="Origem" value={form.origin} onChange={(v) => set('origin', v)} error={err('origin')} placeholder="Ex.: CNF ou Belo Horizonte" />
            <AirportInput label="Destino" value={form.destination} onChange={(v) => set('destination', v)} error={err('destination')} placeholder="Ex.: MCO ou Orlando" />
          </div>
          <div className="field">
            <label htmlFor="name">Apelido do radar <span className="muted">(opcional)</span></label>
            <input id="name" value={form.name} maxLength={120} onChange={(e) => set('name', e.target.value)} placeholder="Ex.: Férias de julho" />
            {err('name') && <p className="field-error">{err('name')}</p>}
          </div>
        </fieldset>

        <fieldset className="card">
          <legend>Datas</legend>
          <p className="muted small">Para uma data exata, preencha só o primeiro campo. Para datas flexíveis, use também o “até”.</p>
          <div className="grid-2">
            <DateField id="dep_start" label="Ida a partir de" value={form.departure_start} min={today} onChange={(v) => set('departure_start', v)} error={err('departure_start')} />
            <DateField id="dep_end" label="Ida até (opcional)" value={form.departure_end} min={form.departure_start || today} onChange={(v) => set('departure_end', v)} error={err('departure_end')} />
          </div>
          {form.trip_type === 'round_trip' && (
            <div className="grid-2">
              <DateField id="ret_start" label="Volta a partir de" value={form.return_start} min={form.departure_start || today} onChange={(v) => set('return_start', v)} error={err('return_start')} />
              <DateField id="ret_end" label="Volta até (opcional)" value={form.return_end} min={form.return_start || form.departure_start || today} onChange={(v) => set('return_end', v)} error={err('return_end')} />
            </div>
          )}
          {combos !== null && (
            <p className={`combo ${combos > maxCombos || combos === 0 ? 'combo-bad' : ''}`} role="status">
              {combos === 0
                ? 'Nenhuma combinação válida: a volta precisa ser depois da ida.'
                : `${combos} ${combos === 1 ? 'combinação' : 'combinações'} de datas (máximo ${maxCombos}).`}
            </p>
          )}
          {err('dates') && <p className="field-error">{err('dates')}</p>}
        </fieldset>

        <fieldset className="card">
          <legend>Passageiros e voo</legend>
          <div className="grid-3">
            <NumberField id="adults" label="Adultos" value={form.adults} min={1} max={9} onChange={(v) => set('adults', v)} error={err('adults')} />
            <NumberField id="children" label="Crianças (2–11)" value={form.children} min={0} max={8} onChange={(v) => set('children', v)} error={err('children')} />
            <NumberField id="infants" label="Bebês de colo" value={form.infants_on_lap} min={0} max={8} onChange={(v) => set('infants_on_lap', v)} error={err('infants_on_lap')} />
          </div>
          <div className="grid-2">
            <div className="field">
              <label htmlFor="cabin">Classe</label>
              <select id="cabin" value={form.cabin_class} onChange={(e) => set('cabin_class', e.target.value)}>
                {(limits?.cabin_classes ?? Object.keys(CABINS)).map((c) => <option key={c} value={c}>{CABINS[c] ?? c}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="stops">Escalas</label>
              <select id="stops" value={form.max_stops} onChange={(e) => set('max_stops', e.target.value)}>
                <option value="">Qualquer</option>
                <option value="0">Só voos diretos</option>
                <option value="1">Até 1 escala</option>
                <option value="2">Até 2 escalas</option>
              </select>
            </div>
          </div>
          <label className="check">
            <input type="checkbox" checked={form.checked_bag} onChange={(e) => set('checked_bag', e.target.checked)} />
            Só tarifas com mala despachada
          </label>
        </fieldset>

        <fieldset className="card">
          <legend>Quanto você quer pagar</legend>
          <p className="muted small">Preço total da viagem para todos os passageiros, em reais. Preencha um ou os dois; basta atender um deles para você ser avisado.</p>
          <div className="grid-2">
            <div className="field">
              <label htmlFor="max_price">Preço máximo (R$)</label>
              <input id="max_price" inputMode="decimal" value={form.max_price} onChange={(e) => set('max_price', e.target.value)} placeholder="Ex.: 2500" aria-invalid={Boolean(err('max_price'))} />
              {err('max_price') && <p className="field-error">{err('max_price')}</p>}
            </div>
            <div className="field">
              <label htmlFor="discount">Abaixo da média (%)</label>
              <input id="discount" inputMode="numeric" value={form.discount_percent} onChange={(e) => set('discount_percent', e.target.value.replace(/\D/g, ''))} placeholder="Ex.: 20" aria-invalid={Boolean(err('discount_percent'))} />
              {err('discount_percent') && <p className="field-error">{err('discount_percent')}</p>}
            </div>
          </div>
          {err('price') && <p className="field-error">{err('price')}</p>}
        </fieldset>

        <fieldset className="card">
          <legend>Monitoramento</legend>
          <div className="segmented" role="radiogroup" aria-label="Frequência">
            {(limits?.frequencies_hours ?? [6, 12, 24]).map((h) => (
              <label key={h} className={form.frequency_hours === h ? 'is-on' : ''}>
                <input type="radio" name="frequency" value={h} checked={form.frequency_hours === h} onChange={() => set('frequency_hours', h)} />
                A cada {h}h
              </label>
            ))}
          </div>
          {err('frequency_hours') && <p className="field-error">{err('frequency_hours')}</p>}
          {!editing && (
            <label className="check">
              <input type="checkbox" checked={form.activate} onChange={(e) => set('activate', e.target.checked)} />
              Ativar o radar agora
            </label>
          )}
        </fieldset>

        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? 'Salvando…' : editing ? 'Salvar alterações' : 'Criar radar'}
          </button>
          <Link to="/" className="btn btn-secondary">Cancelar</Link>
        </div>
      </form>
    </section>
  )
}

function DateField(p: { id: string; label: string; value: string; min?: string; onChange: (v: string) => void; error?: string }) {
  return (
    <div className="field">
      <label htmlFor={p.id}>{p.label}</label>
      <input id={p.id} type="date" value={p.value} min={p.min} onChange={(e) => p.onChange(e.target.value)} aria-invalid={Boolean(p.error)} />
      {p.error && <p className="field-error">{p.error}</p>}
    </div>
  )
}

function NumberField(p: { id: string; label: string; value: number; min: number; max: number; onChange: (v: number) => void; error?: string }) {
  return (
    <div className="field">
      <label htmlFor={p.id}>{p.label}</label>
      <div className="stepper">
        <button type="button" aria-label={`Menos ${p.label}`} disabled={p.value <= p.min} onClick={() => p.onChange(p.value - 1)}>−</button>
        <output id={p.id} aria-live="polite">{p.value}</output>
        <button type="button" aria-label={`Mais ${p.label}`} disabled={p.value >= p.max} onClick={() => p.onChange(p.value + 1)}>+</button>
      </div>
      {p.error && <p className="field-error">{p.error}</p>}
    </div>
  )
}
