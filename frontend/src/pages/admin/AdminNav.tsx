import { NavLink } from 'react-router-dom'

const LINKS = [
  { to: '/admin', label: 'Visão geral', end: true },
  { to: '/admin/usuarios', label: 'Usuários', end: false },
  { to: '/admin/financeiro', label: 'Financeiro', end: false },
  { to: '/admin/notificacoes', label: 'Notificações', end: false },
  { to: '/admin/configuracoes', label: 'Configurações', end: false },
  { to: '/admin/auditoria', label: 'Auditoria', end: false },
  { to: '/admin/saude', label: 'Saúde', end: false },
]

export default function AdminNav() {
  return (
    <nav className="admin-nav" aria-label="Área admin">
      {LINKS.map((l) => <NavLink key={l.to} to={l.to} end={l.end}>{l.label}</NavLink>)}
    </nav>
  )
}
