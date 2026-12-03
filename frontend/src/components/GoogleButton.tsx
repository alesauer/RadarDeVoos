import { useEffect, useRef, useState } from 'react'

const SCRIPT_SRC = 'https://accounts.google.com/gsi/client'
let scriptPromise: Promise<void> | null = null
// O Google pede que initialize() seja chamado uma vez só; vários botões na mesma página
// compartilham essa inicialização e o callback do botão montado por último.
let initializedFor: string | null = null
const callbacks: ((credential: string) => void)[] = []

function loadScript(): Promise<void> {
  scriptPromise ??= new Promise((resolve, reject) => {
    const el = document.createElement('script')
    el.src = SCRIPT_SRC
    el.async = true
    el.onload = () => resolve()
    el.onerror = () => {
      scriptPromise = null
      reject(new Error('gsi'))
    }
    document.head.appendChild(el)
  })
  return scriptPromise
}

type Props = { clientId: string; onCredential: (credential: string) => void }

export default function GoogleButton({ clientId, onCredential }: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const callback = useRef(onCredential)
  callback.current = onCredential
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    const own = (credential: string) => callback.current(credential)
    callbacks.push(own)
    loadScript()
      .then(() => {
        if (cancelled || !ref.current || !window.google) return
        if (initializedFor !== clientId) {
          window.google.accounts.id.initialize({
            client_id: clientId,
            callback: (r) => callbacks[callbacks.length - 1]?.(r.credential),
            ux_mode: 'popup',
          })
          initializedFor = clientId
        }
        window.google.accounts.id.renderButton(ref.current, {
          type: 'standard',
          theme: 'outline',
          size: 'large',
          text: 'continue_with',
          shape: 'rectangular',
          locale: 'pt-BR',
          width: Math.min(ref.current.offsetWidth || 320, 400),
        })
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
      const i = callbacks.indexOf(own)
      if (i >= 0) callbacks.splice(i, 1)
    }
  }, [clientId])

  if (failed) {
    return <p className="field-error" role="alert">Não foi possível carregar o login do Google. Recarregue a página.</p>
  }
  return <div ref={ref} className="google-button" />
}
