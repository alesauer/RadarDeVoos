import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { formatDate, formatDateTime, formatMoney } from '../format'
import PriceHistory from './PriceHistory'
import type { Opportunity, RadarActivity as Activity, RadarRun } from '../types'

export const CATEGORY_LABELS: Record<string, string> = {
  excellent: 'Excelente', great: 'Ótima', good: 'Boa', regular: 'Regular', above: 'Acima da média',
}

export function runSummary(run: RadarRun) {
  if (run.status === 'skipped' || run.status === 'failed') return run.message ?? 'Falhou'
  const parts = []
  if (run.best_price != null) parts.push(`menor preço ${formatMoney(run.best_price)}`)
  parts.push(run.offers_found === 1 ? '1 oferta no critério' : `${run.offers_found} ofertas no critério`)
  if (run.status === 'partial' && run.message) parts.push(run.message)
  return parts.join(' · ')
}

function flights(o: Opportunity) {
  return (o.itinerary?.legs ?? []).map((leg) => {
    const segs = leg.segments
    if (!segs.length) return ''
    const time = (s: string) => s.split('T')[1]?.slice(0, 5) ?? ''
    const nums = segs.map((s) => `${s.carrier_code ?? ''}${s.flight_number ?? ''}`).join(', ')
    const stops = leg.stops === 0 ? 'direto' : `${leg.stops} escala${leg.stops > 1 ? 's' : ''}`
    return `${nums} · ${time(segs[0].departure.time_local)} → ${time(segs[segs.length - 1].arrival.time_local)} · ${stops}`
  })
}

export default function RadarActivity({ radarId }: { radarId: number }) {
  const [data, setData] = useState<Activity | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.get<Activity>(`/v1/radars/${radarId}/activity`).then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar as ofertas.'))
  }, [radarId])

  if (error) return <p className="notice" role="alert">{error}</p>
  if (!data) return <p className="muted small" role="status">Carregando…</p>
  const ref = data.reference

  return (
    <div className="activity">
      <p className="small muted">
        {ref?.reliable && ref.average != null
          ? `Média de referência: ${formatMoney(ref.average)} (${ref.observations} preços em ${ref.distinct_days} dias, últimos ${ref.window_days} dias).`
          : `Média ainda insuficiente (${ref?.observations ?? 0} preços em ${ref?.distinct_days ?? 0} dias; precisa de 10 em 7 dias). Por enquanto só o preço máximo vale.`}
      </p>
      <PriceHistory radarId={radarId} />
      <h3 className="small">Ofertas encontradas</h3>
      {data.opportunities.length === 0 ? (
        <p className="muted small">Nenhuma oferta dentro do seu critério ainda.</p>
      ) : (
        <ul className="offer-list">
          {data.opportunities.map((o) => (
            <li key={o.id}>
              <strong>{formatMoney(o.price, o.currency)}</strong>
              {o.category && <span className="badge">{CATEGORY_LABELS[o.category]}</span>}
              <span className="small"> {formatDate(o.departure_date)}{o.return_date ? ` a ${formatDate(o.return_date)}` : ''}{o.carrier ? ` · ${o.carrier}` : ''}</span>
              {flights(o).map((f, i) => <div key={i} className="small muted">{i === 0 ? 'Ida' : 'Volta'}: {f}</div>)}
              <div className="small muted">
                Visto em {formatDateTime(o.last_seen_at)}{o.last_notified_at ? ` · avisado em ${formatDateTime(o.last_notified_at)}` : ''}
              </div>
            </li>
          ))}
        </ul>
      )}
      <h3 className="small">Últimas consultas</h3>
      {data.runs.length === 0 ? <p className="muted small">Nenhuma consulta ainda.</p> : (
        <ul className="run-list small">
          {data.runs.map((r) => <li key={r.id}>{formatDateTime(r.started_at)}: {runSummary(r)}</li>)}
        </ul>
      )}
    </div>
  )
}
