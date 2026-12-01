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

export type InputFormat = 'text' | 'pdf' | 'csv' | 'table' | 'image' | 'audio' | 'zip' | 'file'
export interface Preferences {
  input_type: 'auto' | InputFormat
  max_credits: number
  quality_weight: number
  speed_weight: number
}
export interface MarketplaceAgent {
  id: string; name: string; description: string; capabilities: string[]; accepts: string[]
  produces: string; credit_cost: number; quality_estimate: number; latency: string; accent: string
  category?: string; available?: boolean; setup?: string | null; trial_available: boolean; match_score?: number; selection_reason?: string
  provider_status?: Array<{provider:string;configured:boolean;required:boolean;status:string}>
  input_schema?: Record<string,any>; output_schema?: Record<string,any>
}
export type CatalogAgent = Pick<MarketplaceAgent, 'id' | 'name' | 'description' | 'capabilities' | 'accepts' | 'produces' | 'credit_cost' | 'quality_estimate' | 'latency' | 'accent' | 'category'>
export interface DiscoveryTask {
  id: string; capability: string; label: string; objective?: string; source_text?: string | null; input_type: InputFormat; depends_on: string | null
}
export interface AgentRun {
  id: string; discovery_id: string; task_id: string; agent_id: string; mode: 'trial' | 'paid'
  charged_credits: number; result: Record<string, any>; created_at: string
}
export interface Discovery {
  id: string; request: string; preferences: Preferences; confirmed: boolean
  interpretation: { status?: 'ready' | 'clarification' | 'unsupported'; summary?: string; question?: string | null; tasks: DiscoveryTask[]; language: string | null; assumptions: string[]; method: string }
  groups: Array<{ task: DiscoveryTask; agents: MarketplaceAgent[] }>
  runs: AgentRun[]
}
export const marketplaceApi = {
  catalog: (): Promise<CatalogAgent[]> => api.get('/marketplace/catalog').then(r => r.data),
  agents: (): Promise<MarketplaceAgent[]> => api.get('/marketplace/agents').then(r => r.data),
  wallet: (): Promise<{balance: number; initial_balance: number}> => api.get('/marketplace/wallet').then(r => r.data),
  discover: (request: string, preferences: Preferences): Promise<Discovery> => api.post('/marketplace/discoveries', {request, preferences}).then(r => r.data),
  discovery: (id: string): Promise<Discovery> => api.get('/marketplace/discoveries/' + id).then(r => r.data),
  confirm: (id: string): Promise<Discovery> => api.post('/marketplace/discoveries/' + id + '/confirm').then(r => r.data),
  execute: (id: string, input: FormData): Promise<AgentRun> => api.post('/marketplace/discoveries/' + id + '/execute', input).then(r => r.data),
  execution: (id: string): Promise<AgentRun> => api.get('/marketplace/executions/' + id).then(r => r.data),
}
