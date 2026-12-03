import { useEffect, useState } from 'react'
import { apiGet } from './api'

type Status = 'loading' | 'ok' | 'error' | 'offline'

export default function App() {
  const [status, setStatus] = useState<Status>(navigator.onLine ? 'loading' : 'offline')

  useEffect(() => {
    const check = () => {
      if (!navigator.onLine) return setStatus('offline')
      setStatus('loading')
      apiGet<{ status: string }>('/health')
        .then((r) => setStatus(r.status === 'ok' ? 'ok' : 'error'))
        .catch(() => setStatus('error'))
    }
    check()
    window.addEventListener('online', check)
    window.addEventListener('offline', check)
    return () => {
      window.removeEventListener('online', check)
      window.removeEventListener('offline', check)
    }
  }, [])

  const labels: Record<Status, string> = {
    loading: 'Verificando a API…',
    ok: 'API online',
    error: 'Não foi possível falar com a API',
    offline: 'Você está sem conexão',
  }

  return (
    <main className="container">
      <img src="/favicon.svg" alt="" width={72} height={72} />
      <h1>Radar de Passagens</h1>
      <p>Diga para onde quer ir, quando e quanto quer pagar. A gente avisa.</p>
      <p className={`status status-${status}`} role="status">{labels[status]}</p>
    </main>
  )
}
