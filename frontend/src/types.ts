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
  summary: { total: number; active: number; paused: number }
  limits: RadarLimits
}
