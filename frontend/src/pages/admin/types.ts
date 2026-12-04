export type AdminUser = {
  id: number
  email: string
  name: string | null
  avatar_url: string | null
  is_admin: boolean
  admin_by_env: boolean
  is_blocked: boolean
  blocked_at: string | null
  blocked_reason: string | null
  max_active_radars: number | null
  effective_max_active: number
  subscription: AdminSubscription
  created_at: string | null
  last_login_at: string | null
  last_seen_at: string | null
  notify_email: boolean
  notify_whatsapp: boolean
  has_whatsapp: boolean
}

export type AdminSubscription = {
  plan: 'free' | 'pro'
  status: string | null
  status_label: string | null
  current_period_end: string | null
  cancel_at_period_end: boolean
  stripe_customer_id: string | null
  stripe_subscription_id: string | null
  updated_at: string | null
  trial_ends_at: string | null
  access: import('../../types').Access
}

export type AdminUserRow = AdminUser & {
  radars: { total: number; active: number }
  usage: {
    queries_month: number
    runs_month: number
    cost_month_usd: number
    queries_30d: number
    runs_30d: number
    cost_30d_usd: number
    notifications_sent: number
    notifications_30d: number
    clicks: number
    active_days_30d: number
  }
}

export type AuditEntry = {
  id: number
  admin_email: string
  action: string
  label: string
  target_user_id: number | null
  target_label: string | null
  detail: Record<string, unknown> | null
  created_at: string
}

export type AdminRadar = {
  id: number
  name: string | null
  origin: string
  destination: string
  trip_type: string
  departure_start: string
  departure_end: string
  return_start: string | null
  return_end: string | null
  status: string
  frequency_hours: number
  max_price: number | null
  discount_percent: number | null
  last_run_at: string | null
  created_at: string
  opportunities: number
  queries_30d: number
  cached_30d: number
  runs_30d: number
  cost_30d_usd: number
}

export type AdminNotification = {
  id: number
  radar_id: number | null
  channel: string
  status: string
  attempts: number
  subject: string | null
  error: string | null
  created_at: string
  sent_at: string | null
}

export type AdminUserDetail = {
  user: AdminUser & { whatsapp_phone: string | null }
  usage: {
    queries_month: number; runs_month: number; cost_month_usd: number
    queries_30d: number; runs_30d: number; cost_30d_usd: number
    active_days_30d: number; links_sent: number; clicks: number; links_clicked: number; last_click_at: string | null
  }
  days: { day: string; queries: number; active: boolean }[]
  radars: AdminRadar[]
  notifications: { by_channel: Record<string, Record<string, number>>; recent: AdminNotification[] }
  audit: AuditEntry[]
}

export type ChannelStats = { sent: number; failed: number; skipped: number; pending: number; total: number; delivery_rate: number | null }

export type Overview = {
  users: { total: number; blocked: number; new_7d: number; new_30d: number; active_1d: number; active_7d: number; active_30d: number }
  radars: { total: number; active: number }
  subscriptions?: { pro: number; past_due: number; canceling: number }
  cost: {
    queries_month: number; cost_month_usd: number; avg_per_active_user_usd: number
    top_users: { user_id: number; email: string; name: string | null; queries: number; cost_usd: number; share: number }[]
  }
  funnel: { step: string; users: number }[]
  days: { day: string; signups: number; active_users: number }[]
  routes: {
    routes: { origin: string; destination: string; radars: number; active: number; users: number; round_trip: number; queries_30d: number; cost_30d_usd: number; best_price_30d: number | null }[]
    departure_months: { month: string; radars: number }[]
    origins: [string, number][]
    destinations: [string, number][]
  }
  notifications: {
    period_days: number
    channels: Record<string, ChannelStats>
    links: { sent: number; clicked: number; clicks: number; click_rate: number | null }
  }
}

export type Setting = {
  key: string
  group: string
  type: 'bool' | 'int' | 'float' | 'int_list'
  label: string
  help: string
  min?: number
  max?: number
  value: unknown
  env_value: unknown
  overridden: boolean
  updated_at: string | null
  updated_by: string | null
}
