import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { LayoutDashboard, LogOut, Menu, Plus, ScrollText, Send, Server, UserCog, X, CloudSun } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { onSlowRequest } from '../services/api'
import logo from '../assets/logo.svg'

const NAV = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/campaigns', label: 'Campaigns', icon: Send },
  { to: '/logs', label: 'Email Logs', icon: ScrollText },
]
const SETTINGS = [
  { to: '/settings/smtp', label: 'SMTP Settings', icon: Server },
  { to: '/settings/account', label: 'Account', icon: UserCog },
]

function NavItem({ to, label, icon: Icon, onClick }) {
  return (
    <NavLink to={to} onClick={onClick}
      className={({ isActive }) => clsx(
        'group flex items-center gap-3 rounded-xl px-3 py-2.5 text-[14px] font-semibold transition-all',
        isActive ? 'bg-white/10 text-white shadow-inner ring-1 ring-white/10' : 'text-slate-400 hover:bg-white/5 hover:text-slate-100',
      )}>
      {({ isActive }) => (<>
        <Icon className={clsx('size-[18px]', isActive ? 'text-brand-300' : 'text-slate-500 group-hover:text-slate-300')} />
        {label}
      </>)}
    </NavLink>
  )
}

function Sidebar({ onNavigate }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  return (
    <div className="flex h-full flex-col bg-ink px-4 pt-5 pb-4">
      <Link to="/dashboard" onClick={onNavigate} className="mb-8 flex items-center gap-2.5 px-2">
        <img src={logo} alt="" className="size-9 rounded-xl shadow-lg shadow-brand-900/50" />
        <div>
          <div className="text-[17px] font-extrabold tracking-tight text-white">Sendwise</div>
          <div className="text-[11px] font-medium text-slate-500">Bulk email automation</div>
        </div>
      </Link>

      <button onClick={() => { navigate('/campaigns/new'); onNavigate?.() }}
        className="mb-6 flex items-center justify-center gap-2 rounded-xl bg-brand-600 px-3 py-2.5 text-sm font-bold text-white shadow-lg shadow-brand-900/40 transition hover:bg-brand-500">
        <Plus className="size-4" strokeWidth={2.6} /> New campaign
      </button>

      <nav className="space-y-1">{NAV.map((n) => <NavItem key={n.to} {...n} onClick={onNavigate} />)}</nav>
      <div className="mt-7 mb-2 px-3 text-[11px] font-bold uppercase tracking-widest text-slate-600">Settings</div>
      <nav className="space-y-1">{SETTINGS.map((n) => <NavItem key={n.to} {...n} onClick={onNavigate} />)}</nav>

      <div className="mt-auto rounded-2xl bg-white/5 p-3 ring-1 ring-white/10">
        <div className="flex items-center gap-3">
          <div className="grid size-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand-400 to-violet-500 text-sm font-bold text-white">
            {(user?.name || user?.email || '?').slice(0, 1).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-semibold text-white">{user?.name}</div>
            <div className="truncate text-xs text-slate-500">{user?.email}</div>
          </div>
          <button onClick={logout} title="Sign out" className="rounded-lg p-2 text-slate-500 transition hover:bg-white/10 hover:text-white">
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  )
}

export default function AppLayout() {
  const [open, setOpen] = useState(false)
  const [slow, setSlow] = useState(false)
  const location = useLocation()
  useEffect(() => onSlowRequest(setSlow), [])
  useEffect(() => { window.scrollTo(0, 0) }, [location.pathname])

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[264px] lg:block"><Sidebar /></aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/50" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-[280px] animate-fade-up">
            <Sidebar onNavigate={() => setOpen(false)} />
            <button onClick={() => setOpen(false)} className="absolute top-5 -right-12 rounded-xl bg-white p-2 shadow" aria-label="Close menu">
              <X className="size-5" />
            </button>
          </div>
        </div>
      )}

      <div className="min-w-0 lg:pl-[264px]">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/80 px-4 backdrop-blur lg:hidden">
          <button onClick={() => setOpen(true)} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100" aria-label="Open menu">
            <Menu className="size-5" />
          </button>
          <img src={logo} alt="" className="size-7 rounded-lg" />
          <span className="font-extrabold tracking-tight">Sendwise</span>
        </header>

        {slow && (
          <div className="sticky top-0 z-20 flex items-center justify-center gap-2 bg-amber-50 px-4 py-2 text-[13px] font-medium text-amber-800 ring-1 ring-amber-200">
            <CloudSun className="size-4" /> Waking up the server — free hosting sleeps when idle, this can take up to a minute…
          </div>
        )}

        <main className="mx-auto max-w-[1280px] px-4 py-7 sm:px-6 lg:px-10 lg:py-10">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

