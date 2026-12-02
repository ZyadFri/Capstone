import { Link } from 'react-router-dom'
import type { ReactNode } from 'react'
import { Sparkles } from 'lucide-react'

// Shared frame for /login and /register — a single centered card on a neutral background. One shell supports both account flows.
export default function AuthShell({
  title,
  description,
  children,
  footer,
}: {
  title: string
  description: string
  children: ReactNode
  footer: ReactNode
}) {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden px-5 py-12" style={{ background: 'var(--background)' }}>
      <div className="relative w-full max-w-[400px]">
        <Link to="/" className="mb-8 flex items-center justify-center gap-2.5">
          <span className="flex h-12 w-12 items-center justify-center rounded-[15px] bg-[#8B1730] text-white shadow-[0_14px_28px_-16px_rgba(122,27,46,.8)]"><Sparkles size={20} /></span>
          <span className="font-display text-[15px] font-semibold tracking-[0.08em]" style={{ color: 'var(--primary)' }}>Promptly</span>
        </Link>

        <div className="surface p-7 shadow-lg">
          <div className="mb-6">
            <h1 className="type-h3" style={{ color: 'var(--foreground)' }}>{title}</h1>
            <p className="text-sm text-slate-500 mt-1.5">{description}</p>
          </div>
          {children}
        </div>

        <p className="mt-6 text-center text-sm text-slate-500">{footer}</p>
      </div>
    </div>
  )
}
