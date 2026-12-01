import { useState, FormEvent } from 'react'
import { Link, useNavigate, useLocation } from 'react-router-dom'
import { Eye, EyeOff, Mail, Lock, User, ArrowRight } from 'lucide-react'
import { authApi } from '../services/api'
import { authError } from '../services/authErrors'
import { useAuthStore } from '../store/auth'
import { authLink, returnPath } from '../services/returnPath'
import AuthShell from '../components/AuthShell'

export default function Register() {
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const { setAuth } = useAuthStore()
  const navigate = useNavigate()
  const next = returnPath(useLocation().search)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (loading) return
    setError('')
    if (!fullName.trim()) { setError('Full name cannot be empty'); return }
    if (Array.from(password).length < 8 || !password.trim()) { setError('Password must contain at least 8 characters'); return }
    if (new TextEncoder().encode(password).length > 72) { setError('Password must be at most 72 UTF-8 bytes'); return }
    if (password !== confirmPassword) { setError('Passwords do not match'); return }
    setLoading(true)
    try {
      const data = await authApi.register(email.trim(), fullName.trim(), password)
      setAuth(data.access_token, { id: data.user_id, email: data.email, full_name: data.full_name })
      navigate(next, { replace: true })
    } catch (err: unknown) {
      setError(authError(err, 'Registration failed'))
    } finally {
      setLoading(false)
    }
  }

  const field = (
    label: string,
    type: string,
    value: string,
    onChange: (v: string) => void,
    placeholder: string,
    Icon: React.ElementType,
    id: string,
    autoComplete: string,
  ) => (
    <div>
      <label htmlFor={id} className="label">{label}</label>
      <div className="relative">
        <Icon size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
        <input
          id={id}
          name={id}
          autoComplete={autoComplete}
          type={type === "password" && showPassword ? "text" : type}
          className={type === "password" ? "input pl-10 pr-10" : "input pl-10"}
          placeholder={placeholder}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          required
        />
        {type === "password" && id === "password" && <button type="button" aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword(!showPassword)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500">{showPassword ? <EyeOff size={16} /> : <Eye size={16} />}</button>}
      </div>
    </div>
  )

  return (
    <AuthShell
      title="Create account"
      description="Create your PROMPTLY workspace."
      footer={
        <>
          Already have an account?{' '}
          <Link to={authLink('/login', next)} className="font-semibold" style={{ color: 'var(--primary)' }}>
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {field('Full name', 'text', fullName, setFullName, 'Jane Smith', User, 'full-name', 'name')}
        {field('Email address', 'email', email, setEmail, 'you@example.com', Mail, 'email', 'email')}
        {field('Password', 'password', password, setPassword, 'Min. 8 characters', Lock, 'password', 'new-password')}
        {field('Confirm password', 'password', confirmPassword, setConfirmPassword, 'Repeat password', Lock, 'confirm-password', 'new-password')}
        <button
          type="submit"
          disabled={loading}
          className="btn-primary w-full justify-center py-3 text-sm disabled:cursor-not-allowed"
        >
          {loading ? (
            <span className="flex items-center gap-2">
              <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              Creating account…
            </span>
          ) : (
            <>Create account <ArrowRight size={15} /></>
          )}
        </button>
      </form>
    </AuthShell>
  )
}
