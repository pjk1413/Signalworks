import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth/AuthContext'
import { Layout } from './components/Layout'
import { ActionLogPage } from './pages/ActionLog'
import { ApprovalQueuePage } from './pages/ApprovalQueue'
import { BotDetailPage } from './pages/BotDetail'
import { BotListPage } from './pages/BotList'
import { LoginPage } from './pages/Login'
import { SchedulesPage } from './pages/Schedules'
import { TaskEditorPage } from './pages/TaskEditor'

function Protected({ children }: { children: React.ReactNode }) {
  const { username, ready } = useAuth()
  if (!ready) return null
  if (!username) return <LoginPage />
  return children
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Protected>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<BotListPage />} />
              <Route path="bots/:botId" element={<BotDetailPage />} />
              <Route path="bots/:botId/tasks/:taskId" element={<TaskEditorPage />} />
              <Route path="schedules" element={<SchedulesPage />} />
              <Route path="approvals" element={<ApprovalQueuePage />} />
              <Route path="action-log" element={<ActionLogPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </Protected>
      </BrowserRouter>
    </AuthProvider>
  )
}
