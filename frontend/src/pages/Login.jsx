import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, CheckCircle2, Lock, Mail, ShieldCheck } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { Button, Field } from '../components/ui'
import logo from '../assets/logo.svg'

const POINTS = [
  'One individual email per recipient — never CC or BCC',
  'Pause, resume and stop campaigns at any time',
  'Automatic retries and full delivery logs',
]

export default function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to={location.state?.from || '/dashboard'} replace />

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await login(email.trim(), password)
      navigate(location.state?.from || '/dashboard', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <div className="relative hidden overflow-hidden bg-ink p-12 lg:flex lg:flex-col">
        <div className="pointer-events-none absolute -top-40 -left-40 size-[520px] rounded-full bg-brand-600/30 blur-3xl" />
        <div className="pointer-events-none absolute -right-32 bottom-0 size-[420px] rounded-full bg-violet-600/20 blur-3xl" />
        <div className="relative flex items-center gap-3">
          <img src={logo} alt="" className="size-10 rounded-xl" />
          <span className="text-xl font-extrabold tracking-tight text-white">Sendwise</span>
        </div>
        <div className="relative my-auto max-w-md">
          <h1 className="text-4xl leading-[1.15] font-extrabold tracking-tight text-white">
            Personal delivery,<br /><span className="bg-gradient-to-r from-brand-300 to-violet-300 bg-clip-text text-transparent">at any scale.</span>
          </h1>
          <p className="mt-4 text-[15px] leading-relaxed text-slate-400">
            Upload your list, write one message, and Sendwise delivers it to every recipient individually — while tracking each email's status.
          </p>
          <ul className="mt-8 space-y-3.5">
            {POINTS.map((p) => (
              <li key={p} className="flex items-start gap-3 text-[14px] text-slate-300">
                <CheckCircle2 className="mt-0.5 size-[18px] shrink-0 text-brand-300" /> {p}
              </li>
            ))}
          </ul>
        </div>
        <div className="relative flex items-center gap-2 text-xs text-slate-500">
          <ShieldCheck className="size-4" /> Administrator access only · Send only to people who agreed to hear from you
        </div>
      </div>

      <div className="flex items-center justify-center px-6 py-12">
        <form onSubmit={submit} className="w-full max-w-sm animate-fade-up">
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <img src={logo} alt="" className="size-9 rounded-xl" />
            <span className="text-lg font-extrabold tracking-tight">Sendwise</span>
          </div>
          <h2 className="text-2xl font-extrabold tracking-tight text-slate-900">Welcome back</h2>
          <p className="mt-1 mb-8 text-sm text-slate-500">Sign in to your admin dashboard.</p>

          {error && <div className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">{error}</div>}

          <Field label="Email" className="mb-4">
            <div className="relative">
              <Mail className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-slate-400" />
              <input className="input pl-10" type="email" autoComplete="username" required autoFocus
                value={email} onChange={(e) => setEmail(e.target.value)} placeholder="admin@company.com" />
            </div>
          </Field>
          <Field label="Password" className="mb-6">
            <div className="relative">
              <Lock className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-slate-400" />
              <input className="input pl-10" type="password" autoComplete="current-password" required
                value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••••" />
            </div>
          </Field>
          <Button type="submit" size="lg" className="w-full" loading={busy}>
            Sign in {!busy && <ArrowRight className="size-4" />}
          </Button>
          <p className="mt-6 text-center text-xs text-slate-400">The first sign-in after a quiet period can take up to a minute while the server wakes up.</p>
        </form>
      </div>
    </div>
  )
}
