import { useEffect, useState } from 'react'
import { marketplaceApi } from '../services/api'
import { useAuthStore } from './auth'

const event = 'promptly:wallet-changed'
export const walletChanged = () => window.dispatchEvent(new Event(event))

export function useWallet(): number | null {
  const token = useAuthStore(s => s.token)
  const [balance, setBalance] = useState<number | null>(null)
  useEffect(() => {
    let active = true
    setBalance(null)
    const refresh = () => {
      if (!token) return
      marketplaceApi.wallet().then(w => { if (active) setBalance(w.balance) }).catch(() => { if (active) setBalance(null) })
    }
    refresh()
    window.addEventListener(event, refresh)
    window.addEventListener('focus', refresh)
    return () => { active = false; window.removeEventListener(event, refresh); window.removeEventListener('focus', refresh) }
  }, [token])
  return balance
}
