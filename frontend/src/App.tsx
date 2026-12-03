import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth'
import Layout from './components/Layout'
import Login from './pages/Login'
import Notifications from './pages/Notifications'
import RadarForm from './pages/RadarForm'
import Radars from './pages/Radars'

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
            <Route path="avisos" element={<Notifications />} />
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
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  )
}
