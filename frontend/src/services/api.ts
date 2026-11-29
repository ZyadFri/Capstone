import axios from 'axios'
import { useAuthStore } from '../store/auth'

const api = axios.create({ baseURL: import.meta.env.VITE_API_URL ? `${import.meta.env.VITE_API_URL}/api` : '/api' })
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})
api.interceptors.response.use((response) => response, (error) => {
  const path = error.config?.url
  const publicAuth = path === '/auth/login' || path === '/auth/register'
  const token = useAuthStore.getState().token
  if (error.response?.status === 401 && !publicAuth && token &&
      error.config?.headers?.Authorization === `Bearer ${token}`) {
    useAuthStore.getState().logout()
  }
  return Promise.reject(error)
})

export default api

export const authApi = {
  login: (email: string, password: string) => api.post('/auth/login', { email, password }).then((response) => response.data),
  register: (email: string, full_name: string, password: string) => api.post('/auth/register', { email, full_name, password }).then((response) => response.data),
  me: () => api.get('/auth/me').then((response) => response.data),
  updateProfile: (data: { full_name?: string; bio?: string; job_title?: string; organization?: string }) => api.patch('/auth/me', data).then((response) => response.data),
  uploadAvatar: (file: File) => { const form = new FormData(); form.append('file', file); return api.post('/auth/me/avatar', form).then((response) => response.data) },
  deleteAvatar: () => api.delete('/auth/me/avatar').then((response) => response.data),
  avatarUrl: (userId: number) => `${api.defaults.baseURL}/auth/users/${userId}/avatar`,
}

export interface MarketplaceAgent {
  id: string; name: string; description: string; capabilities: string[]; accepts: string[]
  produces: string; credit_cost: number; latency: string; accent: string
}
export interface AgentStep {
  id: string; title: string; capability: string; agent_id: string; agent_name: string
  input_type: string; output_type: string; credits: number; selection_reason: string
  depends_on: string[]; status: 'waiting' | 'running' | 'completed' | 'failed'
  output: Record<string, any> | null; started_at: string | null; completed_at: string | null
}
export interface MarketplaceRun {
  id: string; request: string; status: 'awaiting_approval' | 'queued' | 'running' | 'completed' | 'failed'
  created_at: string; approved_at: string | null; completed_at: string | null; credits: number
  steps: AgentStep[]; events: Array<{ at: string; type: string; message: string; step_id?: string }>
  result: { final_artifact: Record<string, any>; artifacts: Array<Record<string, any>> } | null; error: string | null
}
export const marketplaceApi = {
  agents: (): Promise<MarketplaceAgent[]> => api.get('/marketplace/agents').then((response) => response.data),
  plan: (request: string, files: File[]): Promise<MarketplaceRun> => { const form = new FormData(); form.append('request', request); files.forEach((file) => form.append('files', file)); return api.post('/marketplace/plans', form).then((response) => response.data) },
  approve: (runId: string): Promise<MarketplaceRun> => api.post(`/marketplace/runs/${runId}/approve`).then((response) => response.data),
  run: (runId: string): Promise<MarketplaceRun> => api.get(`/marketplace/runs/${runId}`).then((response) => response.data),
}
