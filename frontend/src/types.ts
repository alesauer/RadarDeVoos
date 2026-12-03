export type User = {
  id: number
  email: string
  name: string | null
  avatar_url: string | null
  is_admin: boolean
}

export type TripType = 'one_way' | 'round_trip'
export type RadarStatus = 'active' | 'paused'

export type Radar = {
  id: number
  name: string | null
  origin: string
  destination: string
  trip_type: TripType
  departure_start: string
  departure_end: string
  return_start: string | null
  return_end: string | null
  adults: number
  children: number
  infants_on_lap: number
  cabin_class: string
  max_stops: number | null
  checked_bag: boolean
  max_price: number | null
  discount_percent: number | null
  currency: string
  frequency_hours: number
  status: RadarStatus
  last_run_at: string | null
  next_run_at: string | null
  last_run?: RadarRun | null
  opportunities?: number
}

export type RadarRun = {
  id: number
  started_at: string
  finished_at: string | null
  status: 'success' | 'partial' | 'failed' | 'skipped'
  queries: number
  cached_queries: number
  failed_queries: number
  offers_found: number
  offers_notified: number
  best_price: number | null
  message: string | null
}

export type Segment = {
  carrier_code: string | null
  flight_number: string | null
  departure: { airport: string; time_local: string }
  arrival: { airport: string; time_local: string }
}

export type Opportunity = {
  id: number
  departure_date: string
  return_date: string | null
  price: number
  currency: string
  category: 'excellent' | 'great' | 'good' | 'regular' | 'above' | null
  reference_price: number | null
  discount_percent: number | null
  matched_by: string
  carrier: string | null
  stops: number | null
  itinerary: { legs: { carrier: string | null; stops: number; segments: Segment[] }[] } | null
  first_seen_at: string
  last_seen_at: string
  last_notified_at: string | null
}

export type PriceReference = {
  average: number | null
  observations: number
  distinct_days: number
  window_days: number
  reliable: boolean
}

export type RadarActivity = {
  radar: Radar
  runs: RadarRun[]
  opportunities: Opportunity[]
  reference: PriceReference | null
}

export type Preferences = {
  preferences: { notify_email: boolean; notify_whatsapp: boolean; whatsapp_phone: string | null; email: string }
  available: { search: boolean; email: boolean; whatsapp: boolean }
}

export type RadarLimits = {
  max_active: number
  frequencies_hours: number[]
  default_frequency_hours: number
  max_date_combinations: number
  max_passengers: number
  cabin_classes: string[]
  today: string
}

export type RadarList = {
  radars: Radar[]
  summary: { total: number; active: number; paused: number; opportunities?: number }
  limits: RadarLimits
  search_enabled?: boolean
}
