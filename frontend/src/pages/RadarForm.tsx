import { useEffect, useMemo, useState, type FocusEvent, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, ApiError } from '../api'
import AirportInput, { type Airport } from '../components/AirportInput'
import { countCombinations, formatDate, formatMoney, formatWindow } from '../format'
import type { Radar, RadarLimits, TripType } from '../types'

type DateMode = 'simple' | 'advanced'

type Form = {
  name: string
  origin: string
  destination: string
  trip_type: TripType
  // Modo simples: data de ida, noites e flexibilidade.
  date_mode: DateMode
  dep_date: string
  nights: number
  flex: string
  // Modo avançado: as quatro pontas das janelas.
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

type Limits = RadarLimits & { active?: number }

type Reference = { average: number | null; observations: number; distinct_days: number; reliable: boolean }

const DEFAULT_DISCOUNT = '15'
const MAX_NIGHTS = 90
const IATA = /^[A-Z]{3}$/

const EMPTY: Form = {
  name: '', origin: '', destination: '', trip_type: 'round_trip',
  date_mode: 'simple', dep_date: '', nights: 7, flex: 'exact',
  departure_start: '', departure_end: '', return_start: '', return_end: '',
  adults: 1, children: 0, infants_on_lap: 0, cabin_class: 'economy', max_stops: '', checked_bag: false,
  max_price: '', discount_percent: DEFAULT_DISCOUNT, frequency_hours: 12, activate: true,
}

const CABINS: Record<string, string> = {
  economy: 'Econômica', premium_economy: 'Premium economy', business: 'Executiva', first: 'Primeira classe',
}

const STOPS: Record<string, string> = { '': 'qualquer número de escalas', '0': 'só voos diretos', '1': 'até 1 escala', '2': 'até 2 escalas' }

// Flexibilidade: quantos dias para mais e para menos na ida (dep) e na volta (ret).
type Flex = { key: string; label: string; dep: number; ret: number }
const FLEX_ROUND: Flex[] = [
  { key: 'exact', label: 'Datas exatas', dep: 0, ret: 0 },
  { key: 'd1', label: 'Ida ±1 dia', dep: 1, ret: 0 },
  { key: 'd2', label: 'Ida ±2 dias', dep: 2, ret: 0 },
  { key: 'd3', label: 'Ida ±3 dias', dep: 3, ret: 0 },
  { key: 'b1', label: 'Ida e volta ±1 dia', dep: 1, ret: 1 },
]
const FLEX_ONE: Flex[] = [
  { key: 'exact', label: 'Data exata', dep: 0, ret: 0 },
  { key: 'd1', label: '±1 dia', dep: 1, ret: 0 },
  { key: 'd2', label: '±2 dias', dep: 2, ret: 0 },
  { key: 'd3', label: '±3 dias', dep: 3, ret: 0 },
]

const DAY = 86_400_000
const addDays = (iso: string, n: number) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * DAY).toISOString().slice(0, 10)
const diffDays = (a: string, b: string) => Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / DAY)
const monthFmt = new Intl.DateTimeFormat('pt-BR', { month: 'short', timeZone: 'UTC' })

function flexOptions(trip: TripType, maxCombos: number): Flex[] {
  const list = trip === 'round_trip' ? FLEX_ROUND : FLEX_ONE
  return list.filter((f) => (2 * f.dep + 1) * (trip === 'round_trip' ? 2 * f.ret + 1 : 1) <= maxCombos)
}

function findFlex(trip: TripType, key: string): Flex {
  const list = trip === 'round_trip' ? FLEX_ROUND : FLEX_ONE
  return list.find((f) => f.key === key) ?? list[0]
}

/** As quatro datas que vão para o backend, nos dois modos. */
function windows(f: Form, today: string) {
  if (f.date_mode === 'advanced') {
    return {
      departure_start: f.departure_start,
      departure_end: f.departure_end || f.departure_start,
      return_start: f.trip_type === 'round_trip' ? f.return_start : '',
      return_end: f.trip_type === 'round_trip' ? f.return_end || f.return_start : '',
    }
  }
  if (!f.dep_date) return { departure_start: '', departure_end: '', return_start: '', return_end: '' }
  const flex = findFlex(f.trip_type, f.flex)
  let depStart = addDays(f.dep_date, -flex.dep)
  if (today && depStart < today) depStart = today
  const back = addDays(f.dep_date, f.nights)
  return {
    departure_start: depStart,
    departure_end: addDays(f.dep_date, flex.dep),
    return_start: f.trip_type === 'round_trip' ? addDays(back, -flex.ret) : '',
    return_end: f.trip_type === 'round_trip' ? addDays(back, flex.ret) : '',
  }
}

/** Tenta mostrar um radar salvo no modo simples; se as janelas não encaixam, usa o avançado. */
function fromRadar(r: Radar, today: string): Form {
  const base: Form = {
    ...EMPTY,
    name: r.name ?? '', origin: r.origin, destination: r.destination, trip_type: r.trip_type,
    departure_start: r.departure_start, departure_end: r.departure_end === r.departure_start ? '' : r.departure_end,
    return_start: r.return_start ?? '', return_end: r.return_end && r.return_end !== r.return_start ? r.return_end : '',
    adults: r.adults, children: r.children, infants_on_lap: r.infants_on_lap, cabin_class: r.cabin_class,
    max_stops: r.max_stops == null ? '' : String(r.max_stops), checked_bag: r.checked_bag,
    max_price: r.max_price == null ? '' : String(r.max_price),
    discount_percent: r.discount_percent == null ? '' : String(r.discount_percent),
    frequency_hours: r.frequency_hours, activate: r.status === 'active',
    date_mode: 'advanced',
  }
  const depSpan = diffDays(r.departure_start, r.departure_end)
  if (depSpan % 2) return base
  const dep = depSpan / 2
  const center = addDays(r.departure_start, dep)
  if (today && center < today) return base
  if (r.trip_type === 'one_way') {
    const f = FLEX_ONE.find((x) => x.dep === dep)
    return f ? { ...base, date_mode: 'simple', dep_date: center, flex: f.key } : base
  }
  if (!r.return_start || !r.return_end) return base
  const retSpan = diffDays(r.return_start, r.return_end)
  if (retSpan % 2) return base
  const ret = retSpan / 2
  const nights = diffDays(center, addDays(r.return_start, ret))
  const f = FLEX_ROUND.find((x) => x.dep === dep && x.ret === ret)
  if (!f || nights < 1 || nights > MAX_NIGHTS) return base
  return { ...base, date_mode: 'simple', dep_date: center, nights, flex: f.key }
}

function parseMoney(v: string): number {
  return Number(v.replace(/\s|R\$/g, '').replace(/\./g, '').replace(',', '.'))
}

/** Mesmas regras do backend, para avisar antes de enviar. */
function validate(f: Form, limits: Limits | null): Record<string, string> {
  const e: Record<string, string> = {}
  const today = limits?.today ?? ''
  const horizon = today ? addDays(today, 365) : ''
  const maxCombos = limits?.max_date_combinations ?? 7

  if (!IATA.test(f.origin)) e.origin = 'Escolha o aeroporto de origem na lista (ou digite o código de 3 letras, ex.: CNF).'
  if (!IATA.test(f.destination)) e.destination = 'Escolha o aeroporto de destino na lista (ou digite o código de 3 letras, ex.: MCO).'
  else if (f.origin === f.destination) e.destination = 'Origem e destino devem ser diferentes.'

  if (f.date_mode === 'simple') {
    if (!f.dep_date) e.dep_date = 'Escolha a data de ida.'
    else if (today && f.dep_date < today) e.dep_date = 'A data de ida não pode estar no passado.'
    else if (horizon && f.dep_date > horizon) e.dep_date = 'Escolha uma data em até 12 meses.'
    if (f.trip_type === 'round_trip' && (f.nights < 1 || f.nights > MAX_NIGHTS)) e.nights = `De 1 a ${MAX_NIGHTS} noites.`
  } else {
    if (!f.departure_start) e.departure_start = 'Escolha a data de ida.'
    else if (today && f.departure_start < today) e.departure_start = 'A data de ida não pode estar no passado.'
    if (f.departure_end && f.departure_start && f.departure_end < f.departure_start)
      e.departure_end = 'O fim da janela de ida deve ser igual ou depois do início.'
    else if (horizon && (f.departure_end || f.departure_start) > horizon) e.departure_end = 'Escolha datas em até 12 meses.'
    if (f.trip_type === 'round_trip') {
      if (!f.return_start) e.return_start = 'Escolha a data de volta.'
      if (f.return_end && f.return_start && f.return_end < f.return_start)
        e.return_end = 'O fim da janela de volta deve ser igual ou depois do início.'
    }
    if (!Object.keys(e).some((k) => k.startsWith('departure') || k.startsWith('return'))) {
      const w = windows(f, today)
      const combos = countCombinations(f.trip_type, w.departure_start, w.departure_end, w.return_start, w.return_end)
      if (combos === 0) e.return_start = 'Nenhuma combinação válida: a volta precisa ser depois da ida.'
      else if (combos !== null && combos > maxCombos)
        e.dates = `Essas janelas geram ${combos} combinações de datas; o máximo é ${maxCombos}. Diminua a janela de ida ou de volta.`
    }
  }

  if (f.adults + f.children + f.infants_on_lap > (limits?.max_passengers ?? 9))
    e.adults = `No máximo ${limits?.max_passengers ?? 9} passageiros por radar.`
  if (f.infants_on_lap > f.adults) e.infants_on_lap = 'Cada bebê de colo precisa de um adulto.'

  if (f.max_price.trim()) {
    const v = parseMoney(f.max_price)
    if (!Number.isFinite(v) || v <= 0) e.max_price = 'Informe um valor em reais, ex.: 2500.'
  }
  if (f.discount_percent) {
    const v = Number(f.discount_percent)
    if (v < 1 || v > 90) e.discount_percent = 'O desconto deve ficar entre 1% e 90%.'
  }
  if (!f.max_price.trim() && !f.discount_percent) e.price = 'Defina um preço máximo, um percentual abaixo do normal ou os dois.'
  return e
}

// Campos que, ao serem alterados, limpam também erros relacionados.
const RELATED: Record<string, string[]> = {
  max_price: ['max_price', 'price'], discount_percent: ['discount_percent', 'price'],
  departure_start: ['departure_start', 'dates'], departure_end: ['departure_end', 'dates'],
  return_start: ['return_start', 'dates'], return_end: ['return_end', 'dates'],
  dep_date: ['dep_date', 'departure_start', 'departure_end', 'return_start', 'return_end', 'dates'],
  nights: ['nights', 'return_start', 'return_end', 'dates'], flex: ['dates', 'departure_start', 'departure_end', 'return_start', 'return_end'],
  adults: ['adults', 'infants_on_lap'], infants_on_lap: ['adults', 'infants_on_lap'], children: ['adults'],
}

export default function RadarForm() {
  const { id } = useParams()
  const editing = Boolean(id)
  const navigate = useNavigate()
  const [form, setForm] = useState<Form>(EMPTY)
  const [limits, setLimits] = useState<Limits | null>(null)
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({})
  const [touched, setTouched] = useState<Set<string>>(new Set())
  const [submitted, setSubmitted] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [loading, setLoading] = useState(true)
  const [wasActive, setWasActive] = useState(false)
  const [cities, setCities] = useState<{ origin?: string; destination?: string }>({})
  const [nameEdited, setNameEdited] = useState(false)
  const [moreOpen, setMoreOpen] = useState(false)
  const [reference, setReference] = useState<Reference | null | undefined>(undefined)

  useEffect(() => {
    api.get<Limits>('/v1/radars/limits')
      .then(async (l) => {
        setLimits(l)
        if (id) {
          const r = await api.get<{ radar: Radar }>(`/v1/radars/${id}`)
          const f = fromRadar(r.radar, l.today)
          setForm(f)
          setWasActive(r.radar.status === 'active')
          setNameEdited(Boolean(r.radar.name))
          setMoreOpen(f.cabin_class !== 'economy' || f.max_stops !== '' || f.checked_bag)
        } else {
          const full = l.active != null && l.active >= l.max_active
          setForm((f) => ({ ...f, frequency_hours: l.default_frequency_hours, activate: !full }))
        }
      })
      .catch((e) => setMessage(e instanceof ApiError ? e.message : 'Erro ao carregar.'))
      .finally(() => setLoading(false))
  }, [id])

  const today = limits?.today ?? ''
  const maxCombos = limits?.max_date_combinations ?? 7
  const win = windows(form, today)
  const flexList = flexOptions(form.trip_type, maxCombos)
  const combos = countCombinations(form.trip_type, win.departure_start, win.departure_end, win.return_start, win.return_end)

  const clientErrors = useMemo(() => validate(form, limits), [form, limits])
  // Erro do cliente aparece quando a pessoa já saiu do campo ou tentou salvar; o do servidor, sempre.
  const err = (field: string) =>
    serverErrors[field] ?? ((submitted || touched.has(field)) ? clientErrors[field] : undefined)

  const set = <K extends keyof Form>(key: K, value: Form[K]) => {
    setForm((f) => {
      const next = { ...f, [key]: value }
      // Se a flexibilidade atual deixou de existir (ex.: trocou para só ida), volta para a exata.
      if (key === 'trip_type' && !flexOptions(value as TripType, maxCombos).some((x) => x.key === f.flex)) next.flex = 'exact'
      return next
    })
    const keys = RELATED[key as string] ?? [key as string]
    setServerErrors((e) => (keys.some((k) => k in e) ? Object.fromEntries(Object.entries(e).filter(([k]) => !keys.includes(k))) : e))
  }

  const markTouched = (e: FocusEvent<HTMLFormElement>) => {
    const name = (e.target as unknown as HTMLInputElement).name
    if (name && !touched.has(name)) setTouched((t) => new Set(t).add(name))
  }

  function swap() {
    setForm((f) => ({ ...f, origin: f.destination, destination: f.origin }))
    setCities((c) => ({ origin: c.destination, destination: c.origin }))
    setServerErrors((e) => Object.fromEntries(Object.entries(e).filter(([k]) => k !== 'origin' && k !== 'destination')))
  }

  // Apelido automático: "Belo Horizonte → Orlando · jul".
  const place = (code: string, city?: string) => (city && city.length <= 24 ? city : code)
  const firstDay = win.departure_start || form.dep_date
  const autoName = IATA.test(form.origin) && IATA.test(form.destination)
    ? `${place(form.origin, cities.origin)} → ${place(form.destination, cities.destination)}${firstDay ? ` · ${monthFmt.format(new Date(`${firstDay}T00:00:00Z`)).replace('.', '')}` : ''}`
    : ''

  // Preço de referência da rota (média recente), para orientar o preço máximo.
  const refDate = win.departure_start
  const refKey = IATA.test(form.origin) && IATA.test(form.destination) && form.origin !== form.destination && refDate
    ? new URLSearchParams({
        origin: form.origin, destination: form.destination, departure: refDate, trip_type: form.trip_type,
        cabin_class: form.cabin_class, adults: String(form.adults), children: String(form.children),
        infants_on_lap: String(form.infants_on_lap), checked_bag: form.checked_bag ? '1' : '0',
      }).toString()
    : ''
  useEffect(() => {
    if (!refKey) { setReference(undefined); return }
    const t = window.setTimeout(() => {
      api.get<{ reference: Reference | null }>(`/v1/radars/reference?${refKey}`)
        .then((r) => setReference(r.reference))
        .catch(() => setReference(undefined))
    }, 400)
    return () => window.clearTimeout(t)
  }, [refKey])

  const discount = Number(form.discount_percent) || 0
  const suggested = reference?.average && discount ? Math.round(reference.average * (1 - discount / 100)) : null

  async function submit(e: FormEvent) {
    e.preventDefault()
    setSubmitted(true)
    setMessage(null)
    if (Object.keys(clientErrors).length) {
      setServerErrors({})
      if (['cabin_class', 'max_stops'].some((k) => k in clientErrors)) setMoreOpen(true)
      setMessage('Faltam alguns ajustes: veja os campos marcados.')
      window.setTimeout(() => document.querySelector('[aria-invalid=true], .field-error')?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 0)
      return
    }
    setSaving(true)
    setServerErrors({})
    const body = {
      name: form.name.trim() || autoName,
      origin: form.origin,
      destination: form.destination,
      trip_type: form.trip_type,
      departure_start: win.departure_start,
      departure_end: win.departure_end,
      return_start: form.trip_type === 'round_trip' ? win.return_start : null,
      return_end: form.trip_type === 'round_trip' ? win.return_end : null,
      adults: form.adults,
      children: form.children,
      infants_on_lap: form.infants_on_lap,
      cabin_class: form.cabin_class,
      max_stops: form.max_stops === '' ? null : Number(form.max_stops),
      checked_bag: form.checked_bag,
      max_price: form.max_price.trim() === '' ? null : parseMoney(form.max_price),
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
        const fields = { ...(ex.fields ?? {}) }
        // No modo simples, os erros de janela aparecem junto da data de ida.
        if (form.date_mode === 'simple') {
          for (const k of ['departure_start', 'departure_end', 'return_start', 'return_end']) {
            if (fields[k]) { fields.dep_date ??= fields[k]; delete fields[k] }
          }
        }
        setServerErrors(fields)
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

  const activeCount = limits?.active
  const maxActive = limits?.max_active
  const full = !editing && activeCount != null && maxActive != null && activeCount >= maxActive
  const perDay = Math.round(24 / form.frequency_hours)

  return (
    <section>
      <div className="page-head">
        <h1>{editing ? 'Editar radar' : 'Novo radar'}</h1>
        <Link to="/" className="btn btn-link">Voltar</Link>
      </div>
      {!editing && <p className="muted">Diga para onde quer ir e quanto quer pagar. A gente consulta os preços sozinho e te avisa quando aparecer uma boa oferta.</p>}
      {message && <p className="notice" role="alert">{message}</p>}

      <form className="radar-form" onSubmit={submit} onBlur={markTouched} noValidate>
        <fieldset className="card">
          <legend>1. Para onde</legend>
          <div className="segmented" role="radiogroup" aria-label="Tipo de viagem">
            {(['round_trip', 'one_way'] as const).map((t) => (
              <label key={t} className={form.trip_type === t ? 'is-on' : ''}>
                <input type="radio" name="trip_type" value={t} checked={form.trip_type === t} onChange={() => set('trip_type', t)} />
                {t === 'round_trip' ? 'Ida e volta' : 'Só ida'}
              </label>
            ))}
          </div>
          <div className="route-grid">
            <AirportInput label="Saindo de" name="origin" value={form.origin} onChange={(v) => set('origin', v)}
              onPick={(a: Airport) => setCities((c) => ({ ...c, origin: a.city ?? undefined }))}
              error={err('origin')} placeholder="Cidade ou aeroporto, ex.: Belo Horizonte" />
            <button type="button" className="swap-btn" onClick={swap} aria-label="Inverter origem e destino" title="Inverter origem e destino">⇄ Inverter</button>
            <AirportInput label="Indo para" name="destination" value={form.destination} onChange={(v) => set('destination', v)}
              onPick={(a: Airport) => setCities((c) => ({ ...c, destination: a.city ?? undefined }))}
              error={err('destination')} placeholder="Cidade ou aeroporto, ex.: Orlando" />
          </div>
          <p className="hint">Digite o nome da cidade e escolha o aeroporto na lista.</p>
        </fieldset>

        <fieldset className="card">
          <legend>2. Quando</legend>
          {form.date_mode === 'simple' ? (
            <>
              <div className="grid-2">
                <DateField id="dep_date" label="Ida em" value={form.dep_date} min={today} onChange={(v) => set('dep_date', v)} error={err('dep_date')} />
                {form.trip_type === 'round_trip' && (
                  <NumberField id="nights" label="Quantas noites fora" value={form.nights} min={1} max={MAX_NIGHTS}
                    onChange={(v) => set('nights', v)} error={err('nights')}
                    note={form.dep_date ? `Volta em ${formatDate(addDays(form.dep_date, form.nights))}` : undefined} />
                )}
              </div>
              <div className="field">
                <span className="small" style={{ fontWeight: 600 }}>Suas datas são flexíveis?</span>
                <div className="segmented segmented-sm" role="radiogroup" aria-label="Flexibilidade de datas">
                  {flexList.map((f) => (
                    <label key={f.key} className={form.flex === f.key ? 'is-on' : ''}>
                      <input type="radio" name="flex" value={f.key} checked={form.flex === f.key} onChange={() => set('flex', f.key)} />
                      {f.label}
                    </label>
                  ))}
                </div>
                <p className="hint">Com datas flexíveis o radar compara os dias vizinhos e acha preços melhores.</p>
              </div>
              {form.dep_date && combos !== null && combos > 0 && (
                <p className="combo" role="status">
                  Vamos olhar {form.trip_type === 'round_trip' ? 'ida' : 'voos'} {formatWindow(win.departure_start, win.departure_end)}
                  {form.trip_type === 'round_trip' && <> e volta {formatWindow(win.return_start, win.return_end)}</>}
                  {' '}({combos} {combos === 1 ? 'combinação' : 'combinações'} de datas).
                </p>
              )}
              <button type="button" className="link-btn" onClick={() => {
                setForm((f) => {
                  const w = windows(f, today)
                  return { ...f, date_mode: 'advanced', departure_start: w.departure_start,
                    departure_end: w.departure_end === w.departure_start ? '' : w.departure_end,
                    return_start: w.return_start, return_end: w.return_end === w.return_start ? '' : w.return_end }
                })
              }}>Prefiro escolher as janelas de ida e volta manualmente</button>
            </>
          ) : (
            <>
              <p className="hint">Para uma data exata, preencha só o primeiro campo. Para datas flexíveis, use também o “até”.</p>
              <div className="grid-2">
                <DateField id="departure_start" label="Ida a partir de" value={form.departure_start} min={today} onChange={(v) => set('departure_start', v)} error={err('departure_start')} />
                <DateField id="departure_end" label="Ida até (opcional)" value={form.departure_end} min={form.departure_start || today} onChange={(v) => set('departure_end', v)} error={err('departure_end')} />
              </div>
              {form.trip_type === 'round_trip' && (
                <div className="grid-2">
                  <DateField id="return_start" label="Volta a partir de" value={form.return_start} min={form.departure_start || today} onChange={(v) => set('return_start', v)} error={err('return_start')} />
                  <DateField id="return_end" label="Volta até (opcional)" value={form.return_end} min={form.return_start || form.departure_start || today} onChange={(v) => set('return_end', v)} error={err('return_end')} />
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
              <button type="button" className="link-btn" onClick={() => {
                setForm((f) => ({ ...f, date_mode: 'simple', dep_date: f.dep_date || f.departure_start, flex: 'exact' }))
              }}>Voltar para o modo simples</button>
            </>
          )}
        </fieldset>

        <fieldset className="card">
          <legend>3. Quem vai</legend>
          <div className="grid-3">
            <NumberField id="adults" label="Adultos" value={form.adults} min={1} max={9} onChange={(v) => set('adults', v)} error={serverErrors.adults ?? clientErrors.adults} />
            <NumberField id="children" label="Crianças (2–11)" value={form.children} min={0} max={8} onChange={(v) => set('children', v)} error={err('children')} />
            <NumberField id="infants" label="Bebês de colo" value={form.infants_on_lap} min={0} max={8} onChange={(v) => set('infants_on_lap', v)} error={serverErrors.infants_on_lap ?? clientErrors.infants_on_lap} />
          </div>
          <details className="more-options" open={moreOpen} onToggle={(e) => setMoreOpen((e.target as HTMLDetailsElement).open)}>
            <summary>
              Mais opções
              <span className="muted">{CABINS[form.cabin_class] ?? form.cabin_class} · {STOPS[form.max_stops]} · {form.checked_bag ? 'com mala despachada' : 'mala não obrigatória'}</span>
            </summary>
            <div className="more-body">
              <div className="grid-2">
                <div className="field">
                  <label htmlFor="cabin">Classe</label>
                  <select id="cabin" value={form.cabin_class} onChange={(e) => set('cabin_class', e.target.value)}>
                    {(limits?.cabin_classes ?? Object.keys(CABINS)).map((c) => <option key={c} value={c}>{CABINS[c] ?? c}</option>)}
                  </select>
                  {err('cabin_class') && <p className="field-error">{err('cabin_class')}</p>}
                </div>
                <div className="field">
                  <label htmlFor="stops">Escalas</label>
                  <select id="stops" value={form.max_stops} onChange={(e) => set('max_stops', e.target.value)}>
                    <option value="">Qualquer</option>
                    <option value="0">Só voos diretos</option>
                    <option value="1">Até 1 escala</option>
                    <option value="2">Até 2 escalas</option>
                  </select>
                  {err('max_stops') && <p className="field-error">{err('max_stops')}</p>}
                </div>
              </div>
              <label className="check">
                <input type="checkbox" checked={form.checked_bag} onChange={(e) => set('checked_bag', e.target.checked)} />
                Só tarifas com mala despachada
              </label>
            </div>
          </details>
        </fieldset>

        <fieldset className="card">
          <legend>4. Quando te avisar</legend>
          <p className="hint">Você recebe um aviso quando o preço total da viagem (todos os passageiros) atender a pelo menos uma das regras abaixo.</p>
          <div className="grid-2">
            <div className="field">
              <label htmlFor="discount">Quando ficar abaixo do normal (%)</label>
              <input id="discount" name="discount_percent" inputMode="numeric" value={form.discount_percent}
                onChange={(e) => set('discount_percent', e.target.value.replace(/\D/g, '').slice(0, 2))}
                placeholder={`Ex.: ${DEFAULT_DISCOUNT}`} aria-invalid={Boolean(err('discount_percent'))} />
              <p className="hint">Comparamos com a média de preço dessa rota nos últimos dias.</p>
              {err('discount_percent') && <p className="field-error">{err('discount_percent')}</p>}
            </div>
            <div className="field">
              <label htmlFor="max_price">Ou quando custar até (R$) <span className="muted">(opcional)</span></label>
              <input id="max_price" name="max_price" inputMode="decimal" value={form.max_price}
                onChange={(e) => set('max_price', e.target.value)} placeholder="Ex.: 2500" aria-invalid={Boolean(err('max_price'))} />
              {err('max_price') && <p className="field-error">{err('max_price')}</p>}
            </div>
          </div>
          {reference !== undefined && (
            <div className="ref-box" role="status">
              {reference?.average ? (
                <>
                  <span>
                    {reference.reliable ? 'Preço médio recente dessa rota' : 'Média provisória dessa rota (ainda com poucos dados)'}:{' '}
                    <strong>{formatMoney(reference.average)}</strong>
                    {suggested ? <> · {discount}% abaixo seria <strong>{formatMoney(suggested)}</strong></> : null}.
                  </span>
                  {suggested && String(suggested) !== form.max_price && (
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => set('max_price', String(suggested))}>
                      Usar {formatMoney(suggested)} como preço máximo
                    </button>
                  )}
                </>
              ) : (
                <span>Ainda não temos histórico de preços dessa rota. A média se forma com as primeiras consultas do radar; até lá, só o preço máximo dispara avisos.</span>
              )}
            </div>
          )}
          {err('price') && <p className="field-error">{err('price')}</p>}
        </fieldset>

        <fieldset className="card">
          <legend>5. Com que frequência</legend>
          <div className="segmented" role="radiogroup" aria-label="Frequência">
            {(limits?.frequencies_hours ?? [6, 12, 24]).map((h) => (
              <label key={h} className={form.frequency_hours === h ? 'is-on' : ''}>
                <input type="radio" name="frequency" value={h} checked={form.frequency_hours === h} onChange={() => set('frequency_hours', h)} />
                A cada {h}h
              </label>
            ))}
          </div>
          <p className="hint">Os preços serão consultados {perDay === 1 ? '1 vez' : `${perDay} vezes`} por dia.</p>
          {err('frequency_hours') && <p className="field-error">{err('frequency_hours')}</p>}
          {!editing && (
            <>
              {activeCount != null && maxActive != null && (
                <p className={full ? 'notice' : 'hint'}>
                  {full
                    ? `Você já tem ${activeCount} de ${maxActive} radares ativos, o máximo do seu plano. Este radar será salvo pausado; pause outro para ativá-lo depois.`
                    : `Você tem ${activeCount} de ${maxActive} radares ativos no seu plano.`}
                </p>
              )}
              <label className="check">
                <input type="checkbox" checked={form.activate} disabled={full} onChange={(e) => set('activate', e.target.checked)} />
                Começar a monitorar agora
              </label>
            </>
          )}
          <div className="field">
            <label htmlFor="name">Apelido do radar <span className="muted">(opcional)</span></label>
            <input id="name" value={form.name} maxLength={120}
              onChange={(e) => { setNameEdited(true); set('name', e.target.value) }}
              placeholder={autoName || 'Ex.: Férias de julho'} />
            {!nameEdited && autoName && <p className="hint">Se deixar em branco, o radar se chama “{autoName}”.</p>}
            {err('name') && <p className="field-error">{err('name')}</p>}
          </div>
        </fieldset>

        <Summary form={form} win={win} combos={combos} cities={cities} wasActive={wasActive} editing={editing} full={full} />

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

function Summary(p: {
  form: Form; win: ReturnType<typeof windows>; combos: number | null
  cities: { origin?: string; destination?: string }; wasActive: boolean; editing: boolean; full: boolean
}) {
  const { form, win, combos, cities } = p
  const missing: string[] = []
  const route = IATA.test(form.origin) && IATA.test(form.destination)
  if (!route) missing.push('origem e destino')
  if (!win.departure_start) missing.push('data de ida')
  const priceParts: string[] = []
  const max = form.max_price.trim() ? parseMoney(form.max_price) : NaN
  if (Number.isFinite(max) && max > 0) priceParts.push(`custar até ${formatMoney(max)}`)
  if (form.discount_percent) priceParts.push(`ficar ${form.discount_percent}% abaixo do normal`)
  if (!priceParts.length) missing.push('quando te avisar')

  const who = [`${form.adults} ${form.adults === 1 ? 'adulto' : 'adultos'}`]
  if (form.children) who.push(`${form.children} ${form.children === 1 ? 'criança' : 'crianças'}`)
  if (form.infants_on_lap) who.push(`${form.infants_on_lap} ${form.infants_on_lap === 1 ? 'bebê' : 'bebês'}`)
  const extras = [CABINS[form.cabin_class] ?? form.cabin_class]
  if (form.max_stops !== '') extras.push(STOPS[form.max_stops])
  if (form.checked_bag) extras.push('com mala despachada')

  const label = (code: string, city?: string) => (city ? `${city} (${code})` : code)
  const starts = p.editing ? p.wasActive : form.activate && !p.full

  return (
    <div className="summary-card" aria-live="polite">
      <h2>Resumo do radar</h2>
      {missing.length ? (
        <p className="missing">Falta preencher: {missing.join(', ')}.</p>
      ) : (
        <>
          <p>
            Vamos procurar voos {form.trip_type === 'round_trip' ? 'de ida e volta' : 'só de ida'} de{' '}
            <strong>{label(form.origin, cities.origin)}</strong> para <strong>{label(form.destination, cities.destination)}</strong>,
            ida {win.departure_start === win.departure_end ? 'em' : 'entre'} <strong>{formatWindow(win.departure_start, win.departure_end)}</strong>
            {form.trip_type === 'round_trip' && win.return_start && (
              <> e volta {win.return_start === win.return_end ? 'em' : 'entre'} <strong>{formatWindow(win.return_start, win.return_end)}</strong></>
            )}
            , para {who.join(', ')} ({extras.join(', ').toLowerCase()}).
          </p>
          <p>
            Consultamos a cada <strong>{form.frequency_hours}h</strong>
            {combos ? <> ({combos} {combos === 1 ? 'combinação' : 'combinações'} de datas por consulta)</> : null} e você recebe
            um aviso quando o preço total {priceParts.join(' ou ')}.
          </p>
          {!p.editing && <p className="muted small">{starts ? 'O radar começa a funcionar assim que for criado.' : 'O radar será salvo pausado.'}</p>}
        </>
      )}
    </div>
  )
}

function DateField(p: { id: string; label: string; value: string; min?: string; onChange: (v: string) => void; error?: string }) {
  return (
    <div className="field">
      <label htmlFor={p.id}>{p.label}</label>
      <input id={p.id} name={p.id} type="date" value={p.value} min={p.min} onChange={(e) => p.onChange(e.target.value)} aria-invalid={Boolean(p.error)} />
      {p.error && <p className="field-error">{p.error}</p>}
    </div>
  )
}

function NumberField(p: { id: string; label: string; value: number; min: number; max: number; onChange: (v: number) => void; error?: string; note?: string }) {
  return (
    <div className="field">
      <label htmlFor={p.id}>{p.label}</label>
      <div className="stepper">
        <button type="button" aria-label={`Menos ${p.label}`} disabled={p.value <= p.min} onClick={() => p.onChange(p.value - 1)}>−</button>
        <output id={p.id} aria-live="polite">{p.value}</output>
        <button type="button" aria-label={`Mais ${p.label}`} disabled={p.value >= p.max} onClick={() => p.onChange(p.value + 1)}>+</button>
      </div>
      {p.note && <p className="hint">{p.note}</p>}
      {p.error && <p className="field-error">{p.error}</p>}
    </div>
  )
}
