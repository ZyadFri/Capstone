import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuthStore } from './store/auth'
import Layout from './components/Layout'
import Landing from './pages/Landing'
import Login from './pages/Login'
import Marketplace from './pages/Marketplace'
import ProfilePage from './pages/ProfilePage'
import Register from './pages/Register'

function RequireAuth({ children }: { children: React.ReactNode }) {
  return useAuthStore((state) => state.token) ? <>{children}</> : <Navigate to="/login" replace />
}

export default function App() {
  const token = useAuthStore((state) => state.token)
  return (
    <Routes>
      <Route path="/" element={token ? <Navigate to="/marketplace" replace /> : <Landing />} />
      <Route path="/login" element={token ? <Navigate to="/marketplace" replace /> : <Login />} />
      <Route path="/register" element={token ? <Navigate to="/marketplace" replace /> : <Register />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route path="/marketplace" element={<Marketplace />} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>
      <Route path="*" element={<Navigate to={token ? '/marketplace' : '/'} replace />} />
    </Routes>
  )
}
