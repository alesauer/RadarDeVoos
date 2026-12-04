import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError, setPaymentRequiredHandler } from './api'
import { useAuth } from './auth'
import type { Subscription } from './types'

type BillingCtx = {
  sub: Subscription | null
  refresh: () => Promise<Subscription | null>
  /** Pergunta direto ao Stripe (volta do Checkout/portal), sem esperar o webhook. */
  sync: (sessionId?: string | null) => Promise<Subscription | null>
  /** Abre o Checkout (assinar) ou o portal (gerenciar). Devolve a mensagem de erro, se houver. */
  open: (what: 'checkout' | 'portal') => Promise<string | null>
}

const Ctx = createContext<BillingCtx | null>(null)

export function BillingProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const [sub, setSub] = useState<Subscription | null>(null)

  const refresh = useCallback(async () => {
    try {
      const d = await api.get<{ subscription: Subscription }>('/v1/billing')
      setSub(d.subscription)
      return d.subscription
    } catch { return null }
  }, [])

  const sync = useCallback(async (sessionId?: string | null) => {
    try {
      const d = await api.post<{ subscription: Subscription }>('/v1/billing/sync', sessionId ? { session_id: sessionId } : {})
      setSub(d.subscription)
      return d.subscription
    } catch { return refresh() }
  }, [refresh])

  const open = useCallback(async (what: 'checkout' | 'portal') => {
    try {
      const { url } = await api.post<{ url: string }>(`/v1/billing/${what}`)
      window.location.assign(url)
      return null
    } catch (e) {
      if (e instanceof ApiError && e.code === 'already_subscribed') await sync()
      return e instanceof ApiError ? e.message : 'Não foi possível abrir o Stripe agora.'
    }
  }, [sync])

  useEffect(() => {
    if (!user) { setSub(null); return }
    refresh()
    // Uma chamada barrada por falta de assinatura (402) atualiza o estado e mostra a tela de pagamento.
    setPaymentRequiredHandler(() => { refresh() })
    const onFocus = () => { if (document.visibilityState === 'visible') refresh() }
    document.addEventListener('visibilitychange', onFocus)
    return () => { document.removeEventListener('visibilitychange', onFocus); setPaymentRequiredHandler(() => {}) }
  }, [user, refresh])

  return <Ctx.Provider value={{ sub, refresh, sync, open }}>{children}</Ctx.Provider>
}

export function useBilling() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useBilling fora do BillingProvider')
  return ctx
}

export function shortDate(iso: string | null) {
  if (!iso) return ''
  return new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: '2-digit' }).format(new Date(iso))
}
