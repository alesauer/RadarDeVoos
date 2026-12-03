import { useEffect, useState } from 'react'

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> }

const DISMISS_KEY = 'radar.install.dismissed'

export function isStandalone() {
  return window.matchMedia?.('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true
}

export function isIOS() {
  return /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
}

// O evento pode chegar antes do React montar: guardamos aqui.
let deferred: InstallEvent | null = null
const listeners = new Set<() => void>()
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault()
  deferred = e as InstallEvent
  listeners.forEach((fn) => fn())
})
window.addEventListener('appinstalled', () => {
  deferred = null
  listeners.forEach((fn) => fn())
})

/** Oferta de instalação: botão nativo (Android/Chrome) ou instrução (iPhone). */
export function useInstall() {
  const [, force] = useState(0)
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(DISMISS_KEY) === '1')
  useEffect(() => {
    const fn = () => force((n) => n + 1)
    listeners.add(fn)
    return () => { listeners.delete(fn) }
  }, [])
  const standalone = isStandalone()
  const mode: 'prompt' | 'ios' | null = standalone ? null : deferred ? 'prompt' : isIOS() ? 'ios' : null
  return {
    mode: dismissed ? null : mode,
    canInstall: !standalone && deferred != null,
    async install() {
      if (!deferred) return
      await deferred.prompt()
      await deferred.userChoice.catch(() => null)
      deferred = null
      force((n) => n + 1)
    },
    dismiss() {
      localStorage.setItem(DISMISS_KEY, '1')
      setDismissed(true)
    },
  }
}

export function useOnline() {
  const [online, setOnline] = useState(() => navigator.onLine)
  useEffect(() => {
    const on = () => setOnline(true)
    const off = () => setOnline(false)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off) }
  }, [])
  return online
}

/** Chama ``fn`` quando o app volta para a frente (útil no app instalado, que fica aberto). */
export function useRefreshOnFocus(fn: () => void) {
  useEffect(() => {
    let last = Date.now()
    const handler = () => {
      if (document.visibilityState === 'visible' && Date.now() - last > 30_000) {
        last = Date.now()
        fn()
      }
    }
    document.addEventListener('visibilitychange', handler)
    return () => document.removeEventListener('visibilitychange', handler)
  }, [fn])
}
