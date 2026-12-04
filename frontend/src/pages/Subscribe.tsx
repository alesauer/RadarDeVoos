import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useBilling, shortDate } from '../billing'

/** Tela de pagamento: aparece sozinha quando o teste grátis acaba, e em /assinar (link do WhatsApp). */
export default function Subscribe() {
  const { sub, open, sync } = useBilling()
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  if (!sub) return <p className="muted" role="status">Carregando…</p>
  const { access } = sub
  const pro = sub.plan === 'pro'

  async function go(what: 'checkout' | 'portal') {
    setBusy(true); setMsg(null)
    const err = await open(what)
    if (err) { setMsg({ ok: false, text: err }); setBusy(false) }
  }

  async function check() {
    setBusy(true); setMsg(null)
    const s = await sync()
    setMsg(s?.plan === 'pro'
      ? { ok: true, text: 'Assinatura confirmada! Seus radares voltaram a funcionar.' }
      : { ok: false, text: 'Ainda não encontramos um pagamento confirmado para esta conta.' })
    setBusy(false)
  }

  return (
    <section className="profile paywall">
      <div className="card profile-section">
        {pro ? (
          <>
            <h1>Sua assinatura está ativa</h1>
            <p>Plano Pro: até {sub.max_active} radares ativos{sub.current_period_end ? `, renova em ${shortDate(sub.current_period_end)}` : ''}.</p>
            <div className="radar-actions">
              <Link to="/" className="btn btn-primary">Ver meus radares</Link>
              <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => go('portal')}>Gerenciar assinatura</button>
            </div>
          </>
        ) : (
          <>
            <h1>{access.state === 'expired' ? 'Seu teste grátis acabou' : 'Assine o Radar Pro'}</h1>
            {access.state === 'expired' && (
              <p>Seus {access.trial_days} dias de teste terminaram{access.trial_ends_at ? ` em ${shortDate(access.trial_ends_at)}` : ''} e os seus radares estão parados. Assine para voltar a receber as ofertas.</p>
            )}
            {access.state === 'trial' && (
              <p>Você ainda tem {access.trial_days_left} {access.trial_days_left === 1 ? 'dia' : 'dias'} de teste grátis. Assinando agora, nada muda nos seus radares.</p>
            )}
            <ul className="paywall-list">
              <li>Até {sub.pro_max_active} radares ativos ao mesmo tempo</li>
              <li>Avisos de ofertas por e-mail e WhatsApp</li>
              <li>Histórico de preços de cada rota</li>
              <li>Pagamento seguro pelo Stripe; cancele quando quiser</li>
            </ul>
            {msg && <p className={`notice ${msg.ok ? 'notice-ok' : ''}`} role={msg.ok ? 'status' : 'alert'}>{msg.text}</p>}
            <div className="radar-actions">
              {sub.enabled && <button type="button" className="btn btn-primary" disabled={busy} onClick={() => go('checkout')}>Assinar agora</button>}
              {sub.has_customer && <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={check}>Já paguei, atualizar</button>}
            </div>
            {!sub.enabled && <p className="muted small">As assinaturas ainda não estão disponíveis.</p>}
          </>
        )}
        <p className="muted small"><Link to="/perfil">Meu perfil</Link> · dúvidas? Responda o aviso que você recebeu.</p>
      </div>
    </section>
  )
}
