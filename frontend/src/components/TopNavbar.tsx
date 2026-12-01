import { useMemo, useState } from 'react'
import { ChevronDown, LogOut, Menu, Sparkles, User as UserIcon, WalletCards } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuthStore } from '../store/auth'
import Avatar from './Avatar'
import { useWallet } from '../store/wallet'

export default function TopNavbar() {
  const { user, logout } = useAuthStore()
  const balance = useWallet()
  const [menuOpen, setMenuOpen] = useState(false)
  const [navOpen, setNavOpen] = useState(false)
  const navigate = useNavigate()
  const shortName = useMemo(() => (user?.full_name || user?.email || 'Creator').split(/\s+/)[0], [user])
  return (
    <header className="workspace-navbar relative z-50 h-[78px] shrink-0 bg-[#fff8f9] px-2 pt-2 lg:px-3">
      <div className="workspace-navbar-inner flex h-[64px] items-center rounded-[20px] border border-[#ecdde1] bg-white px-4 shadow-[0_10px_28px_-22px_rgba(76,21,39,.35)] lg:px-5">
        <Link to="/" aria-label="Promptly home" className="flex items-center gap-3"><div className="flex h-10 w-10 items-center justify-center rounded-[13px] bg-[#8B1730] text-white"><Sparkles size={18} /></div><div><p className="font-display text-[18px] font-semibold tracking-[.06em] text-[#7A1B2E]">PROMPTLY</p><p className="mt-1 text-[10px] font-semibold uppercase tracking-[.14em] text-[#a9838c]">AI agent marketplace</p></div></Link>
        <div className="mx-auto hidden items-center gap-2 rounded-full border border-[#eee5e7] bg-[#fcfafb] px-4 py-2 text-[11px] text-slate-500 md:flex"><span className="h-1.5 w-1.5 rounded-full bg-[#27a66f]" /> Agent discovery workspace</div>
        <div className="ml-auto flex items-center gap-2"><div className="hidden items-center gap-2 rounded-full border border-[#eee5e7] bg-[#fcfafb] px-3 py-2 text-[11px] font-semibold text-[#62545a] sm:flex"><WalletCards size={14} className="text-[#8B1730]" /> {balance === null ? '—' : Number(balance.toFixed(1)).toLocaleString()} credits</div><div className="relative"><button onClick={() => setMenuOpen(!menuOpen)} className="flex items-center gap-2 rounded-full border border-[#f1e8ea] bg-[#faf6f7] py-1 pl-1 pr-2.5"><Avatar user={user} size={34} /><span className="hidden text-[12px] font-semibold text-[#2e384b] sm:block">{shortName}</span><ChevronDown size={13} className="text-slate-400" /></button>{menuOpen && <><button aria-label="Close menu" className="fixed inset-0 z-10 cursor-default" onClick={() => setMenuOpen(false)} /><div className="absolute right-0 top-full z-20 mt-3 w-56 overflow-hidden rounded-2xl border border-[#eadde1] bg-white py-1.5 shadow-[0_18px_45px_-20px_rgba(30,20,25,.35)]"><button onClick={() => { setMenuOpen(false); navigate('/profile') }} className="flex w-full items-center gap-2.5 px-3.5 py-2.5 text-[12px] text-slate-700 hover:bg-[#fff7f9]"><UserIcon size={14} /> Profile</button><button onClick={() => { logout(); navigate('/') }} className="flex w-full items-center gap-2.5 border-t border-[#f1eaec] px-3.5 py-2.5 text-[12px] text-red-600 hover:bg-red-50"><LogOut size={14} /> Sign out</button></div></>}</div><div className="relative lg:hidden"><button type="button" aria-label="Open workspace navigation" aria-expanded={navOpen} className="rounded-lg p-2 text-[#8b1730]" onClick={()=>setNavOpen(v=>!v)}><Menu size={20}/></button>{navOpen&&<><button aria-label="Close workspace navigation" className="fixed inset-0 z-10 cursor-default" onClick={()=>setNavOpen(false)}/><nav className="absolute right-0 top-full z-20 mt-3 w-48 rounded-xl border bg-white p-2 shadow-lg" aria-label="Workspace navigation">{[['/','Home'],['/marketplace','Orchestrator'],['/agents','Agent registry'],['/workflow','Workflow Studio'],['/optimization','Optimization Lab'],['/arena','Agent Arena'],['/learning','Learning Lab'],['/profile','Profile']].map(([url,label])=><Link key={url} to={url} onClick={()=>setNavOpen(false)} className="block rounded-lg px-3 py-2 text-xs font-semibold text-[#8b1730] hover:bg-[#fff7f9]">{label}</Link>)}</nav></>}</div></div>
      </div>
    </header>
  )
}
