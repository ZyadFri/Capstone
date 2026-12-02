import { NavLink } from 'react-router-dom'
import { Bot, Boxes, Brain, CircleHelp, Home, Sparkles, UserRound, Workflow, SlidersHorizontal, Swords } from 'lucide-react'
import clsx from 'clsx'

const links = [
  { to: '/', label: 'Home', Icon: Home, end: true },
  { to: '/marketplace', label: 'Orchestrator', Icon: Sparkles, end: false },
  { to: '/agents', label: 'Agent registry', Icon: Boxes, end: false },
  { to: '/workflow', label: 'Workflow Studio', Icon: Workflow, end: true },
  { to: '/optimization', label: 'Optimization Lab', Icon: SlidersHorizontal, end: true },
  { to: '/arena', label: 'Agent Arena', Icon: Swords, end: true },
  { to: '/learning', label: 'Learning Lab', Icon: Brain, end: true },
  { to: '/profile', label: 'Profile', Icon: UserRound, end: true },
]

export default function HomeSidebar() {
  return (
    <aside className="workspace-sidebar hidden w-60 shrink-0 flex-col border-r border-[#eaeaec] bg-white lg:flex">
      <div className="border-b border-[#eaeaec] px-4 pb-4 pt-5">
        <div className="flex items-center gap-3 rounded-[13px] border border-slate-200 bg-slate-50 px-3 py-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#8B1730] text-white shadow-[0_10px_20px_-12px_rgba(122,27,46,.8)]"><Bot size={17} /></div>
          <div><p className="font-display text-[15px] font-semibold tracking-[.04em] text-[#7a1b2e]">PROMPTLY</p><p className="mt-0.5 text-[9.5px] font-semibold uppercase tracking-[.11em] text-[#818691]">Agent marketplace</p></div>
        </div>
      </div>
      <nav className="min-h-0 flex-1 overflow-y-auto px-3 py-4">
        <p className="px-3 pb-2 text-[10px] font-bold uppercase tracking-[.11em] text-[#626873]">Workspace</p>
        <div className="space-y-1">
          {links.map(({ to, label, Icon, end }) => (
            <NavLink key={label} to={to} end={end} className={({ isActive }) => clsx('flex items-center gap-2.5 rounded-[10px] px-3 py-2.5 text-[13px] transition', isActive && !to.includes('#') ? 'bg-[#f1e9eb] font-semibold text-[#7a1b2e]' : 'text-[#5d626b] hover:bg-[#f8f4f5] hover:text-[#25272c]')}>
              <Icon size={14} /><span>{label}</span>
            </NavLink>
          ))}
        </div>
      </nav>
      <div className="p-3"><div className="rounded-[15px] border border-[#eaeaec] bg-[#ffffff] p-4"><CircleHelp size={16} className="text-[#8B1730]" /><p className="mt-2 text-[12px] font-semibold text-[#3f444c]">Describe the outcome</p><p className="mt-1 text-[11px] leading-4 text-slate-600">Describe your goal, review the interpretation, and choose the agents you want to run.</p></div></div>
    </aside>
  )
}
