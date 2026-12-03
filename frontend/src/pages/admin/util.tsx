export function ago(iso: string | null) {
  if (!iso) return 'nunca'
  const min = Math.round((Date.now() - Date.parse(iso)) / 60_000)
  if (min < 1) return 'agora há pouco'
  if (min < 60) return `há ${min} min`
  const h = Math.round(min / 60)
  if (h < 48) return `há ${h} h`
  return `há ${Math.round(h / 24)} dias`
}

export function usd(value: number) {
  return `US$ ${value.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function num(value: number) {
  return value.toLocaleString('pt-BR')
}

export function pct(value: number | null | undefined) {
  return value == null ? '—' : `${value.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`
}

const dayFmt = new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: '2-digit', timeZone: 'UTC' })
export function shortDay(iso: string) {
  return dayFmt.format(new Date(`${iso}T00:00:00Z`))
}

const CHANNELS: Record<string, string> = { email: 'E-mail', whatsapp: 'WhatsApp' }
export const channelLabel = (c: string) => CHANNELS[c] ?? c

const STATUS: Record<string, string> = { sent: 'Enviado', failed: 'Falhou', skipped: 'Sem canal', pending: 'Na fila' }
export const notificationStatus = (s: string) => STATUS[s] ?? s

/** Barras de uma série por dia, com o valor no título (aparece ao passar o mouse ou tocar). */
export function DailyBars({ data, label, highlightLabel, format = num }: {
  data: { day: string; value: number; highlight?: boolean }[]
  label: string
  highlightLabel?: string
  format?: (n: number) => string
}) {
  const max = Math.max(1, ...data.map((d) => d.value))
  const total = data.reduce((a, d) => a + d.value, 0)
  return (
    <figure className="bars" aria-label={`${label}: total ${format(total)}`}>
      {highlightLabel && (
        <div className="bars-strip" aria-label={highlightLabel}>
          {data.map((d) => <i key={d.day} className={d.highlight ? 'on' : ''} title={`${shortDay(d.day)}: ${d.highlight ? 'abriu o app' : 'não abriu'}`} />)}
        </div>
      )}
      <div className="bars-plot">
        {data.map((d, i) => (
          <div key={d.day} title={`${shortDay(d.day)}: ${format(d.value)}${d.highlight ? ' · abriu o app' : ''}`}>
            <span style={{ height: `${(d.value / max) * 100}%` }} />
            {(i === data.length - 1 || (i % 10 === 0 && data.length - 1 - i >= 4)) && <small>{shortDay(d.day)}</small>}
          </div>
        ))}
      </div>
      <figcaption className="small muted">{label} · máximo {format(max === 1 && total === 0 ? 0 : max)} num dia · total {format(total)}</figcaption>
    </figure>
  )
}

export function Avatar({ url, name }: { url: string | null; name: string }) {
  if (url) return <img className="avatar" src={url} alt="" width={36} height={36} referrerPolicy="no-referrer" />
  return <span className="avatar avatar-letter" aria-hidden>{name.slice(0, 1).toUpperCase()}</span>
}
