import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './hooks/useAuth'
import AppLayout from './layouts/AppLayout'
import { PageLoader } from './components/ui'
import Login from './pages/Login'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const Campaigns = lazy(() => import('./pages/Campaigns'))
const CampaignEditor = lazy(() => import('./pages/CampaignEditor'))
const CampaignDetail = lazy(() => import('./pages/CampaignDetail'))
const Logs = lazy(() => import('./pages/Logs'))
const SmtpSettings = lazy(() => import('./pages/SmtpSettings'))
const Account = lazy(() => import('./pages/Account'))
const NotFound = lazy(() => import('./pages/NotFound'))

function RequireAuth({ children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <div className="grid h-screen place-items-center"><PageLoader /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Lazy><Dashboard /></Lazy>} />
        <Route path="/campaigns" element={<Lazy><Campaigns /></Lazy>} />
        <Route path="/campaigns/new" element={<Lazy><CampaignEditor /></Lazy>} />
        <Route path="/campaigns/:id" element={<Lazy><CampaignDetail /></Lazy>} />
        <Route path="/campaigns/:id/edit" element={<Lazy><CampaignEditor /></Lazy>} />
        <Route path="/logs" element={<Lazy><Logs /></Lazy>} />
        <Route path="/settings/smtp" element={<Lazy><SmtpSettings /></Lazy>} />
        <Route path="/settings/account" element={<Lazy><Account /></Lazy>} />
        <Route path="*" element={<Lazy><NotFound /></Lazy>} />
      </Route>
    </Routes>
  )
}

function Lazy({ children }) {
  return <Suspense fallback={<PageLoader />}>{children}</Suspense>
}
