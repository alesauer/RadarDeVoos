import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../api'
import { formatDate, formatMoney } from '../format'
import type { PriceHistory as History } from '../types'

const PERIODS: Record<number, string> = { 7: '7 dias', 30: '30 dias', 90: '90 dias', 180: '6 meses', 365: '1 ano' }
const TREND_LABEL = { down: 'Caindo', up: 'Subindo', stable: 'Estável', unknown: 'Sem dados suficientes' } as const
const TREND_ICON = { down: '↘', up: '↗', stable: '→', unknown: '·' } as const

type Point = { day: string; value: number; extra?: string }

function niceTicks(min: number, max: number, count = 4) {
  if (min === max) { min = min * 0.9; max = max * 1.1 || 1 }
  const raw = (max - min) / count
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw
  const lo = Math.floor(min / step) * step
  const hi = Math.ceil(max / step) * step
  const ticks: number[] = []
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.round(v * 100) / 100)
  return ticks
}

const compactMoney = (v: number) =>
  v >= 10_000 ? `R$ ${(v / 1000).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mil` : `R$ ${Math.round(v).toLocaleString('pt-BR')}`

function Chart({ points, average, maxPrice }: { points: Point[]; average: number | null; maxPrice: number | null }) {
  const wrap = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(600)
  const [hover, setHover] = useState<number | null>(null)

  useLayoutEffect(() => {
    const el = wrap.current
    if (!el) return
    const update = () => setWidth(Math.max(260, el.clientWidth))
    update()
    const ro = new ResizeObserver(update)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const height = 220
  const pad = { top: 14, right: 12, bottom: 26, left: 64 }
  const values = points.map((p) => p.value)
  const refs = [average, maxPrice].filter((v): v is number => v != null)
  const lo = Math.min(...values, ...refs)
  const hi = Math.max(...values, ...refs)
  const ticks = niceTicks(lo, hi)
  const yMin = ticks[0]
  const yMax = ticks[ticks.length - 1]
  const innerW = width - pad.left - pad.right
  const innerH = height - pad.top - pad.bottom
  const x = (i: number) => pad.left + (points.length === 1 ? innerW / 2 : (i / (points.length - 1)) * innerW)
  const y = (v: number) => pad.top + innerH - ((v - yMin) / (yMax - yMin || 1)) * innerH
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ')
  const labelIdx = points.length <= 2 ? points.map((_, i) => i) : [0, Math.floor((points.length - 1) / 2), points.length - 1]

  function onMove(e: React.PointerEvent<SVGSVGElement>) {
    const rect = e.currentTarget.getBoundingClientRect()
    const px = e.clientX - rect.left
    const step = points.length > 1 ? innerW / (points.length - 1) : innerW
    const i = Math.round((px - pad.left) / step)
    setHover(Math.min(points.length - 1, Math.max(0, i)))
  }

  const h = hover != null ? points[hover] : null
  return (
    <div className="chart" ref={wrap}>
      <svg width={width} height={height} role="img" aria-label="Gráfico do menor preço por dia"
        onPointerMove={onMove} onPointerLeave={() => setHover(null)} onPointerDown={onMove}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.left} x2={width - pad.right} y1={y(t)} y2={y(t)} className="chart-grid" />
            <text x={pad.left - 8} y={y(t)} className="chart-axis" textAnchor="end" dominantBaseline="middle">{compactMoney(t)}</text>
          </g>
        ))}
        {labelIdx.map((i) => (
          <text key={i} x={x(i)} y={height - 6} className="chart-axis"
            textAnchor={points.length > 1 && i === 0 ? 'start' : points.length > 1 && i === points.length - 1 ? 'end' : 'middle'}>
            {formatDate(points[i].day)}
          </text>
        ))}
        {average != null && (
          <g>
            <line x1={pad.left} x2={width - pad.right} y1={y(average)} y2={y(average)} className="chart-ref chart-ref-avg" />
          </g>
        )}
        {maxPrice != null && (
          <g>
            <line x1={pad.left} x2={width - pad.right} y1={y(maxPrice)} y2={y(maxPrice)} className="chart-ref chart-ref-max" />
          </g>
        )}
        {points.length > 1 && <path d={path} className="chart-line" />}
        {points.length <= 31 && points.map((p, i) => (
          <circle key={p.day} cx={x(i)} cy={y(p.value)} r={3} className="chart-dot" />
        ))}
        {h && hover != null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={pad.top} y2={pad.top + innerH} className="chart-cross" />
            <circle cx={x(hover)} cy={y(h.value)} r={5} className="chart-dot chart-dot-active" />
          </g>
        )}
        <rect x={pad.left} y={pad.top} width={innerW} height={innerH} fill="transparent" />
      </svg>
      <ul className="chart-legend small" aria-label="Legenda">
        <li><span className="key key-line" aria-hidden /> Menor preço do dia</li>
        {average != null && <li><span className="key key-avg" aria-hidden /> Média {formatMoney(average)}</li>}
        {maxPrice != null && <li><span className="key key-max" aria-hidden /> Seu preço máximo {formatMoney(maxPrice)}</li>}
      </ul>
      {h && hover != null && (
        <div className="chart-tip" style={{ left: Math.min(Math.max(x(hover), 80), width - 80), top: Math.max(y(h.value) - 12, 0) }}>
          <strong>{formatMoney(h.value)}</strong>
          <span>{formatDate(h.day)}</span>
          {h.extra && <span>{h.extra}</span>}
        </div>
      )}
    </div>
  )
}

export default function PriceHistory({ radarId }: { radarId: number }) {
  const [days, setDays] = useState(30)
  const [data, setData] = useState<History | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setError(null)
    api.get<History>(`/v1/radars/${radarId}/history?days=${days}`).then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Erro ao carregar o histórico.'))
  }, [radarId, days])

  const view = useMemo(() => {
    if (!data) return null
    if (data.series.length >= 2 || data.route_series.length < 2) {
      return {
        source: 'radar' as const,
        points: data.series.map((p) => ({ day: p.day, value: p.min, extra: `${p.count} preço${p.count > 1 ? 's' : ''} no dia · média ${formatMoney(p.avg)}` })),
      }
    }
    return {
      source: 'route' as const,
      points: data.route_series.map((p) => ({ day: p.day, value: p.min, extra: `mediana ${formatMoney(p.median)}` })),
    }
  }, [data])

  if (error) return <p className="notice" role="alert">{error}</p>
  if (!data || !view) return <p className="muted small" role="status">Carregando histórico…</p>
  const { stats } = data
  const ref = data.reference?.reliable ? data.reference.average : null
  const average = ref ?? stats.average

  return (
    <div className="history">
      <div className="history-head">
        <h3 className="small">Histórico de preços</h3>
        <div className="segmented segmented-sm" role="radiogroup" aria-label="Período">
          {data.allowed_days.map((d) => (
            <label key={d} className={d === days ? 'is-on' : ''}>
              <input type="radio" name={`period-${radarId}`} checked={d === days} onChange={() => setDays(d)} />
              {PERIODS[d] ?? `${d} dias`}
            </label>
          ))}
        </div>
      </div>

      {view.points.length === 0 ? (
        <p className="muted small">Ainda não há preços neste período. O gráfico aparece depois das primeiras consultas.</p>
      ) : (
        <>
          <dl className="stats stats-4 stats-compact">
            <div><dt>Agora</dt><dd>{stats.current != null ? formatMoney(stats.current) : '—'}</dd></div>
            <div><dt>Média</dt><dd>{average != null ? formatMoney(average) : '—'}</dd></div>
            <div><dt>Mais barato</dt><dd>{stats.lowest ? formatMoney(stats.lowest.price) : '—'}{stats.lowest && <small> {formatDate(stats.lowest.day)}</small>}</dd></div>
            <div>
              <dt>Tendência</dt>
              <dd className={`trend trend-${stats.trend.direction}`}>
                <span aria-hidden>{TREND_ICON[stats.trend.direction]} </span>{TREND_LABEL[stats.trend.direction]}
                {stats.trend.percent != null && stats.trend.direction !== 'unknown' && <small> {stats.trend.percent > 0 ? '+' : ''}{stats.trend.percent.toLocaleString('pt-BR')}%</small>}
              </dd>
            </div>
          </dl>
          <Chart points={view.points} average={average} maxPrice={data.max_price} />
          <p className="muted small">
            {view.source === 'radar'
              ? 'Menor preço encontrado em cada dia, entre as datas que o radar consulta.'
              : 'Este radar ainda tem poucos dados: o gráfico mostra o histórico desta rota com os mesmos passageiros e cabine.'}
            {ref != null ? ' A linha tracejada é a média de referência usada para medir o desconto.' : average != null ? ' A linha tracejada é a média do período.' : ''}
            {' '}Tendência compara os últimos 7 dias com os 7 anteriores.
          </p>
          <details className="small">
            <summary>Ver como tabela</summary>
            <table className="table">
              <thead><tr><th>Dia</th><th>Menor preço</th><th>{view.source === 'radar' ? 'Preços no dia' : 'Mediana'}</th></tr></thead>
              <tbody>
                {view.source === 'radar'
                  ? data.series.slice().reverse().map((p) => <tr key={p.day}><td>{formatDate(p.day)}</td><td>{formatMoney(p.min)}</td><td>{p.count}</td></tr>)
                  : data.route_series.slice().reverse().map((p) => <tr key={p.day}><td>{formatDate(p.day)}</td><td>{formatMoney(p.min)}</td><td>{formatMoney(p.median)}</td></tr>)}
              </tbody>
            </table>
          </details>
        </>
      )}
    </div>
  )
}
