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

export type Usage = {
  month: string
  queries: number
  cached_queries: number
  failed_queries: number
  runs: number
  spent_usd: number
  budget_usd: number
  percent: number
  alert: boolean
  exceeded: boolean
  alert_percent: number
  cost_per_1000_usd: number
  projected_queries: number
  projected_usd: number
  daily: { day: string; queries: number }[]
}

export type Preferences = {
  profile: { name: string | null; email: string; avatar_url: string | null; is_admin: boolean }
  preferences: { notify_budget_alert: boolean; notify_system_alerts: boolean; notify_whatsapp_every_run: boolean; notify_email: boolean; notify_whatsapp: boolean; whatsapp_phone: string | null; email: string }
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

export type HistoryPoint = { day: string; min: number; avg: number; count: number }
export type RoutePoint = { day: string; min: number; median: number }
export type Trend = { direction: 'down' | 'up' | 'stable' | 'unknown'; percent: number | null }

export type PriceHistory = {
  days: number
  allowed_days: number[]
  currency: string
  series: HistoryPoint[]
  route_series: RoutePoint[]
  stats: {
    current: number | null
    current_day: string | null
    average: number | null
    average_of_daily_min: number | null
    lowest: { price: number; day: string } | null
    highest: { price: number; day: string } | null
    observations: number
    trend: Trend
  }
  reference: PriceReference | null
  max_price: number | null
}

export type SystemEvent = {
  id: number
  created_at: string
  level: 'info' | 'warning' | 'error'
  source: string
  message: string
  detail: Record<string, unknown> | null
  radar_id: number | null
  alerted_at: string | null
}

export type SystemHealth = {
  generated_at: string
  status: 'ok' | 'attention'
  problems: string[]
  integrations: { search: boolean; email: boolean; whatsapp: boolean; sentry: boolean }
  worker: { heartbeat_at: string | null; last_run_at: string | null; overdue_radars: number }
  last_24h: {
    runs: number; runs_failed: number; runs_partial: number
    notifications_sent: number; notifications_failed: number; notifications_pending: number
    errors: number; warnings: number
  }
  backup: {
    last_success_at: string | null
    last_success: { file?: string; bytes?: number; kept?: number; keep_days?: number; uploaded?: boolean } | null
    last_failure_at: string | null
    last_failure: string | null
    max_age_hours: number
  }
  retention: {
    last_at: string | null
    counts: Record<string, number> | null
    days: { observations: number; summaries: number; notifications: number; logs: number }
  }
  alerts: { recipients: number; interval_minutes: number }
}

export type Subscription = {
  enabled: boolean
  plan: 'free' | 'pro'
  status: string | null
  status_label: string | null
  current_period_end: string | null
  cancel_at_period_end: boolean
  has_customer: boolean
  access: Access
  max_active: number
  free_max_active: number
  pro_max_active: number
}

export type Access = {
  has_access: boolean
  state: 'open' | 'subscribed' | 'admin' | 'trial' | 'expired'
  trial_ends_at: string | null
  trial_days: number
  trial_days_left: number
}
