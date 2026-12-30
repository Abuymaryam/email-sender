import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { PageLoader } from './components/ui'
import { ToastProvider } from './components/Toast'
import { AuthProvider, useAuth } from './hooks/useAuth'
import { AppLayout } from './layouts/AppLayout'
import { CampaignDetail } from './pages/CampaignDetail'
import { Campaigns } from './pages/Campaigns'
import { Dashboard } from './pages/Dashboard'
import { Login } from './pages/Login'
import { Logs } from './pages/Logs'
import { Recipients } from './pages/Recipients'
import { SenderAccounts } from './pages/SenderAccounts'
import { Settings } from './pages/Settings'
import { Templates } from './pages/Templates'

function Protected() {
  const { user, loading } = useAuth()
  if (loading) return <PageLoader label="Checking your session…" />
  if (!user) return <Login />
  return <AppLayout />
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Protected />}>
              <Route index element={<Dashboard />} />
              <Route path="accounts" element={<SenderAccounts />} />
              <Route path="templates" element={<Templates />} />
              <Route path="recipients" element={<Recipients />} />
              <Route path="campaigns" element={<Campaigns />} />
              <Route path="campaigns/:id" element={<CampaignDetail />} />
              <Route path="logs" element={<Logs />} />
              <Route path="settings" element={<Settings />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  )
}
