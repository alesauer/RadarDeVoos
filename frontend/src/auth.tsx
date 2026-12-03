import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, setSessionExpiredHandler, tokens } from './api'
import type { User } from './types'

type AuthState = {
  user: User | null
  loading: boolean
  loginWithGoogle: (credential: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(Boolean(tokens.access))

  const logout = useCallback(() => {
    tokens.clear()
    setUser(null)
    window.google?.accounts.id.disableAutoSelect()
    api.post('/v1/auth/logout').catch(() => {})
  }, [])

  useEffect(() => {
    setSessionExpiredHandler(() => setUser(null))
    if (!tokens.access) return
    api
      .get<{ user: User }>('/v1/auth/me')
      .then((r) => setUser(r.user))
      .catch(() => tokens.clear())
      .finally(() => setLoading(false))
  }, [])

  const loginWithGoogle = useCallback(async (credential: string) => {
    const r = await api.post<{ access_token: string; refresh_token: string; user: User }>(
      '/v1/auth/google',
      { credential },
    )
    tokens.set(r.access_token, r.refresh_token)
    setUser(r.user)
  }, [])

  return <AuthContext.Provider value={{ user, loading, loginWithGoogle, logout }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth fora do AuthProvider')
  return ctx
}
