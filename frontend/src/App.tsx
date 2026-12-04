import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth'
import { BillingProvider } from './billing'
import Layout from './components/Layout'
import Audit from './pages/admin/Audit'
import Finance from './pages/admin/Finance'
import Health from './pages/admin/Health'
import Notifications from './pages/admin/Notifications'
import Overview from './pages/admin/Overview'
import AdminSettings from './pages/admin/Settings'
import UserDetail from './pages/admin/UserDetail'
import Users from './pages/admin/Users'
import Login from './pages/Login'
import Profile from './pages/Profile'
import RadarForm from './pages/RadarForm'
import Radars from './pages/Radars'
import Subscribe from './pages/Subscribe'

function AppRoutes() {
  const { user, loading } = useAuth()
  if (loading) return <p className="muted page" role="status">Carregando…</p>
  return (
    <Routes>
      <Route element={<Layout />}>
        {user ? (
          <>
            <Route index element={<Radars />} />
            <Route path="radares/novo" element={<RadarForm />} />
            <Route path="radares/:id/editar" element={<RadarForm />} />
            <Route path="perfil" element={<Profile />} />
            <Route path="assinar" element={<Subscribe />} />
            {user.is_admin && (
              <>
                <Route path="admin" element={<Overview />} />
                <Route path="admin/usuarios" element={<Users />} />
                <Route path="admin/usuarios/:id" element={<UserDetail />} />
                <Route path="admin/notificacoes" element={<Notifications />} />
                <Route path="admin/configuracoes" element={<AdminSettings />} />
                <Route path="admin/financeiro" element={<Finance />} />
                <Route path="admin/auditoria" element={<Audit />} />
                <Route path="admin/saude" element={<Health />} />
              </>
            )}
            <Route path="avisos" element={<Navigate to="/perfil" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </>
        ) : (
          <Route path="*" element={<Login />} />
        )}
      </Route>
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <BillingProvider>
          <AppRoutes />
        </BillingProvider>
      </AuthProvider>
    </BrowserRouter>
  )
}
