import { useEffect, useState } from 'react'
import { authApi } from './services/api'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuthStore } from './store/auth'
import { authLink, returnPath } from './services/returnPath'
import Layout from './components/Layout'
import Landing from './pages/Landing'
import Workspace from './pages/Workspace'
import LearningLab from './pages/LearningLab'
import GuidedWorkflow from './pages/GuidedWorkflow'
import { WorkflowStudio, AgentArena, OptimizationLab } from './pages/Studio'
import Login from './pages/Login'
import Marketplace, { ReviewRequest, Recommendations, ExecuteAgent, ExecutionResult, AgentRegistry } from './pages/Marketplace'
import ProfilePage from './pages/ProfilePage'
import Register from './pages/Register'

function RequireAuth({ children }: { children: React.ReactNode }) {
  const location = useLocation()
  return useAuthStore((state) => state.token) ? <>{children}</> : <Navigate to={authLink('/login', location.pathname + location.search)} replace />
}

export default function App() {
  const token = useAuthStore((state) => state.token)
  const location = useLocation()
  const [verified, setVerified] = useState<string | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    if (!token) { setVerified(null); setFailed(null); return }
    let cancelled = false
    setFailed(null)
    authApi.me().then((user) => {
      if (!cancelled && useAuthStore.getState().token === token) {
        useAuthStore.getState().setAuth(token, user)
        setVerified(token)
      }
    }).catch(() => {
      if (!cancelled && useAuthStore.getState().token === token) setFailed(token)
    })
    return () => { cancelled = true }
  }, [token, retry])

  if (token && verified !== token) {
    return <main className="flex min-h-screen items-center justify-center px-5">
      <div className="surface max-w-sm space-y-4 p-7 text-center">
        <h1 className="type-h3">{failed === token ? 'Could not verify your session' : 'Restoring your session…'}</h1>
        {failed === token && <>
          <p className="text-sm text-slate-500">Check that the backend is running, then try again.</p>
          <button className="btn-primary w-full justify-center" onClick={() => { setFailed(null); setRetry((value) => value + 1) }}>Try again</button>
          <button className="text-sm text-slate-500" onClick={() => useAuthStore.getState().logout()}>Sign out</button>
        </>}
      </div>
    </main>
  }

  return (
    <Routes>
      {!token && <Route path="/" element={<Landing />} />}
      <Route path="/login" element={token ? <Navigate to={returnPath(location.search)} replace /> : <Login />} />
      <Route path="/register" element={token ? <Navigate to={returnPath(location.search)} replace /> : <Register />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        {token && <Route path="/" element={<Workspace />} />}
        <Route path="/marketplace" element={<Marketplace />} />
        <Route path="/marketplace/review/:id" element={<ReviewRequest />} />
        <Route path="/marketplace/recommendations/:id" element={<Recommendations />} />
        <Route path="/marketplace/run/:id/:taskId/:agentId" element={<ExecuteAgent />} />
        <Route path="/marketplace/results/:runId" element={<ExecutionResult />} />
        <Route path="/marketplace/guided/:id" element={<GuidedWorkflow />} />
        <Route path="/agents" element={<AgentRegistry />} />
        <Route path="/learning" element={<LearningLab />} />
        <Route path="/workflow" element={<WorkflowStudio />} />
        <Route path="/optimization" element={<OptimizationLab />} />
        <Route path="/arena" element={<AgentArena />} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
