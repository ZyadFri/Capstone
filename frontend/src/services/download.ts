import api from './api'

// Fetch protected images through the shared authentication interceptor.
export async function fetchAuthenticatedBlob(url: string): Promise<Blob> {
  const base = api.defaults.baseURL ?? ''
  const path = base && url.startsWith(base) ? url.slice(base.length) : url
  const res = await api.get(path, { responseType: 'blob' })
  return res.data as Blob
}
