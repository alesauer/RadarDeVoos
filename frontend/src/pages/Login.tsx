import { useEffect, useState } from 'react'
import { api, ApiError, LOGIN_NOTICE_KEY } from '../api'
import { useAuth } from '../auth'
import GoogleButton from '../components/GoogleButton'

type AuthConfig = { google_enabled: boolean; google_client_id: string | null }

export default function Login() {
  const { loginWithGoogle } = useAuth()
  const [config, setConfig] = useState<AuthConfig | null>(null)
  const [error, setError] = useState<string | null>(() => {
    const notice = sessionStorage.getItem(LOGIN_NOTICE_KEY)
    sessionStorage.removeItem(LOGIN_NOTICE_KEY)
    return notice
  })
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.get<AuthConfig>('/v1/auth/config')
      .then(setConfig)
      .catch(() => setError('Não foi possível falar com o servidor. Tente de novo em instantes.'))
  }, [])

  async function handleCredential(credential: string) {
    setBusy(true)
    setError(null)
    try {
      await loginWithGoogle(credential)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Não foi possível entrar. Tente de novo.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="login">
      <div className="login-hero">
        <h1>Diga para onde quer ir. A gente vigia o preço.</h1>
        <p className="lead">
          Crie radares com a rota, as datas e quanto você quer pagar. Quando aparecer uma passagem que
          encaixa, você recebe um aviso.
        </p>
      </div>
      <div className="card login-card">
        <h2>Entrar ou criar conta</h2>
        <p className="muted">Use sua conta Google. Na primeira vez, sua conta é criada automaticamente.</p>
        {config === null && !error && <p className="muted" role="status">Carregando…</p>}
        {config && !config.google_enabled && (
          <p className="notice" role="alert">
            O login com Google ainda não foi configurado neste ambiente (falta a variável GOOGLE_CLIENT_ID).
          </p>
        )}
        {config?.google_enabled && config.google_client_id && (
          <GoogleButton clientId={config.google_client_id} onCredential={handleCredential} />
        )}
        {busy && <p className="muted" role="status">Entrando…</p>}
        {error && <p className="field-error" role="alert">{error}</p>}
      </div>
    </section>
  )
}
