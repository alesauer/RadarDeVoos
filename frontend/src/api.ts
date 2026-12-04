export const API_URL = import.meta.env.VITE_API_URL ?? '/api'

const ACCESS_KEY = 'radar.access'
const REFRESH_KEY = 'radar.refresh'
export const LOGIN_NOTICE_KEY = 'radar.login-notice'

export class ApiError extends Error {
  status: number
  code?: string
  fields?: Record<string, string>
  constructor(status: number, message: string, code?: string, fields?: Record<string, string>) {
    super(message)
    this.status = status
    this.code = code
    this.fields = fields
  }
}

export const tokens = {
  get access() { return localStorage.getItem(ACCESS_KEY) },
  get refresh() { return localStorage.getItem(REFRESH_KEY) },
  set(access: string, refresh?: string) {
    localStorage.setItem(ACCESS_KEY, access)
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
  },
}

// Avisado quando a sessão não pode ser renovada (o app volta para o login).
let onSessionExpired: () => void = () => {}
export function setSessionExpiredHandler(fn: () => void) { onSessionExpired = fn }

// Avisado quando a API recusa por falta de assinatura (teste grátis acabou).
let onPaymentRequired: () => void = () => {}
export function setPaymentRequiredHandler(fn: () => void) { onPaymentRequired = fn }

let refreshing: Promise<boolean> | null = null
async function refreshAccess(): Promise<boolean> {
  const refresh = tokens.refresh
  if (!refresh) return false
  refreshing ??= fetch(`${API_URL}/v1/auth/refresh`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${refresh}`, Accept: 'application/json' },
  })
    .then(async (r) => {
      if (!r.ok) return false
      tokens.set((await r.json()).access_token)
      return true
    })
    .catch(() => false)
    .finally(() => { refreshing = null })
  return refreshing
}

async function request<T>(method: string, path: string, body?: unknown, retry = true): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (tokens.access) headers.Authorization = `Bearer ${tokens.access}`

  let resp: Response
  try {
    resp = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Sem conexão com o servidor. Verifique sua internet e tente de novo.')
  }

  if (resp.status === 401 && retry && tokens.refresh) {
    if (await refreshAccess()) return request<T>(method, path, body, false)
    tokens.clear()
    onSessionExpired()
  }
  if (resp.status === 204) return undefined as T

  const data = await resp.json().catch(() => ({}))
  if (resp.status === 403 && data.code === 'blocked') {
    // Conta bloqueada pelo administrador: sai e mostra o motivo na tela de login.
    sessionStorage.setItem(LOGIN_NOTICE_KEY, data.error)
    tokens.clear()
    onSessionExpired()
  }
  if (resp.status === 402) onPaymentRequired()
  if (!resp.ok) {
    throw new ApiError(resp.status, data.error ?? `Erro inesperado (HTTP ${resp.status}).`, data.code, data.fields)
  }
  return data as T
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  del: (path: string) => request<void>('DELETE', path),
  delWithBody: (path: string, body: unknown) => request<void>('DELETE', path, body),
}

export async function apiGet<T>(path: string): Promise<T> {
  return api.get<T>(path)
}
