import type { Radar } from './types'

const dateFmt = new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: 'short', timeZone: 'UTC' })
const dateTimeFmt = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' })

export function formatDate(iso: string) {
  return dateFmt.format(new Date(`${iso}T00:00:00Z`)).replace('.', '')
}

export function formatWindow(start: string, end: string | null) {
  if (!end || end === start) return formatDate(start)
  return `${formatDate(start)} a ${formatDate(end)}`
}

export function formatDateTime(iso: string) {
  return dateTimeFmt.format(new Date(iso))
}

export function formatMoney(value: number, currency = 'BRL') {
  return new Intl.NumberFormat('pt-BR', { style: 'currency', currency }).format(value)
}

export function passengers(r: Pick<Radar, 'adults' | 'children' | 'infants_on_lap'>) {
  const parts = [`${r.adults} ${r.adults === 1 ? 'adulto' : 'adultos'}`]
  if (r.children) parts.push(`${r.children} ${r.children === 1 ? 'criança' : 'crianças'}`)
  if (r.infants_on_lap) parts.push(`${r.infants_on_lap} ${r.infants_on_lap === 1 ? 'bebê' : 'bebês'}`)
  return parts.join(', ')
}

export function priceCriteria(r: Pick<Radar, 'max_price' | 'discount_percent' | 'currency'>) {
  const parts: string[] = []
  if (r.max_price != null) parts.push(`até ${formatMoney(r.max_price, r.currency)}`)
  if (r.discount_percent != null) parts.push(`${r.discount_percent}% abaixo da média`)
  return parts.join(' ou ')
}

const DAY = 86_400_000

export function countCombinations(
  tripType: string, depStart: string, depEnd: string, retStart: string, retEnd: string,
): number | null {
  if (!depStart) return null
  const ds = Date.parse(depStart)
  const de = Date.parse(depEnd || depStart)
  if (Number.isNaN(ds) || Number.isNaN(de) || de < ds) return null
  if (tripType === 'one_way') return Math.round((de - ds) / DAY) + 1
  if (!retStart) return null
  const rs = Date.parse(retStart)
  const re = Date.parse(retEnd || retStart)
  if (Number.isNaN(rs) || Number.isNaN(re) || re < rs) return null
  let total = 0
  for (let d = ds; d <= de; d += DAY) {
    const first = Math.max(rs, d)
    if (first <= re) total += Math.round((re - first) / DAY) + 1
  }
  return total
}
