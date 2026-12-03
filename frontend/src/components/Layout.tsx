import { Link, Outlet } from 'react-router-dom'
import { useAuth } from '../auth'

export default function Layout() {
  const { user, logout } = useAuth()
  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">
          <img src="/favicon.svg" alt="" width={28} height={28} />
          <span>Radar de Passagens</span>
        </Link>
        {user && (
          <div className="account">
            <Link to="/avisos" className="btn btn-link btn-sm">Avisos</Link>
            <span className="account-email" title={user.email}>{user.name ?? user.email}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={logout}>Sair</button>
          </div>
        )}
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  )
}
