import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth'
import { shortDate, useBilling } from '../billing'
import Subscribe from '../pages/Subscribe'
import { useInstall, useOnline } from '../pwa'

const ICONS: Record<string, string> = {
  radar: 'M12 3a9 9 0 1 0 9 9M12 7a5 5 0 1 0 5 5M12 12l7-7',
  plus: 'M12 5v14M5 12h14',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 4-6 8-6s8 2 8 6',
  pulse: 'M3 12h4l3-7 4 14 3-7h4',
}

function Icon({ name }: { name: string }) {
  return (
    <svg className="tab-icon" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={ICONS[name]} />
    </svg>
  )
}

function InstallBanner() {
  const { mode, install, dismiss } = useInstall()
  if (!mode) return null
  return (
    <div className="install-banner" role="region" aria-label="Instalar o app">
      <img src="/pwa-192x192.png" alt="" width={40} height={40} />
      <p className="small">
        {mode === 'prompt'
          ? <>Instale o Radar na tela inicial para abrir como app.</>
          : <>No iPhone: toque em <strong>Compartilhar</strong> <span aria-hidden>⎋</span> e depois em <strong>Adicionar à Tela de Início</strong>.</>}
      </p>
      {mode === 'prompt' && <button type="button" className="btn btn-primary btn-sm" onClick={install}>Instalar</button>}
      <button type="button" className="btn btn-link btn-sm" onClick={dismiss} aria-label="Dispensar">Agora não</button>
    </div>
  )
}

function TrialBanner() {
  const { sub } = useBilling()
  const { pathname } = useLocation()
  if (!sub || sub.access.state !== 'trial' || pathname === '/assinar') return null
  const { trial_days_left: left, trial_days: total, trial_ends_at: end } = sub.access
  const first = left >= total
  return (
    <div className="notice notice-ok trial-banner" role="status">
      <p className="small">
        {first
          ? <>Bem-vindo! Você tem <strong>{total} dias</strong> para testar o Radar à vontade, sem cartão.</>
          : <>Teste grátis: {left === 1 ? <>falta <strong>1 dia</strong></> : <>faltam <strong>{left} dias</strong></>}{end ? ` (até ${shortDate(end)})` : ''}.</>}
      </p>
      {sub.enabled && !first && <Link to="/assinar" className="btn btn-secondary btn-sm">Assinar</Link>}
    </div>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const online = useOnline()
  const { canInstall, install } = useInstall()
  const { sub } = useBilling()
  const { pathname } = useLocation()
  // Teste vencido e sem assinatura: só a tela de pagamento (o perfil continua acessível).
  const locked = Boolean(user && sub && !sub.access.has_access && !['/perfil', '/assinar'].includes(pathname))
  const links = user
    ? [
        { to: '/', label: 'Radares', icon: 'radar', end: true },
        { to: '/radares/novo', label: 'Novo', icon: 'plus', end: false },
        { to: '/perfil', label: 'Perfil', icon: 'user', end: false },
        ...(user.is_admin ? [{ to: '/admin', label: 'Admin', icon: 'pulse', end: false }] : []),
      ]
    : []

  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">
          <img src="/favicon.svg" alt="" width={28} height={28} />
          <span>Radar de Passagens</span>
        </Link>
        {user && (
          <nav className="topnav" aria-label="Principal">
            {links.map((l) => <NavLink key={l.to} to={l.to} end={l.end} className="btn btn-link btn-sm">{l.label}</NavLink>)}
          </nav>
        )}
        {!user && <a href="#entrar" className="btn btn-primary btn-sm">Entrar</a>}
        {user && (
          <div className="account">
            {canInstall && <button type="button" className="btn btn-secondary btn-sm hide-mobile" onClick={install}>Instalar app</button>}
            <span className="account-email" title={user.email}>{user.name ?? user.email}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={logout}>Sair</button>
          </div>
        )}
      </header>
      {!online && <p className="offline-banner" role="status">Sem internet. Mostrando o que já estava carregado; as ações voltam quando a conexão voltar.</p>}
      <main className={`page ${user ? 'has-tabbar' : 'page-landing'}`}>
        {user && <InstallBanner />}
        {user && <TrialBanner />}
        {locked ? <Subscribe /> : <Outlet />}
      </main>
      {user && (
        <nav className="tabbar" aria-label="Navegação">
          {links.map((l) => (
            <NavLink key={l.to} to={l.to} end={l.end}>
              <Icon name={l.icon} />
              <span>{l.label}</span>
            </NavLink>
          ))}
        </nav>
      )}
    </>
  )
}
