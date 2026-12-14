import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import clsx from 'clsx'
import { ChevronLeft, ChevronRight, Loader2, X } from 'lucide-react'

export function Button({ variant = 'primary', size = 'md', loading, icon: Icon, children, className, ...props }) {
  const styles = {
    primary: 'bg-brand-600 text-white hover:bg-brand-700 shadow-sm shadow-brand-600/20 focus-visible:ring-brand-200',
    secondary: 'bg-white text-slate-700 border border-slate-200 hover:bg-slate-50 hover:border-slate-300 shadow-xs focus-visible:ring-slate-200',
    ghost: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 focus-visible:ring-slate-200',
    danger: 'bg-rose-600 text-white hover:bg-rose-700 shadow-sm shadow-rose-600/20 focus-visible:ring-rose-200',
    'danger-ghost': 'text-rose-600 hover:bg-rose-50 focus-visible:ring-rose-100',
    success: 'bg-emerald-600 text-white hover:bg-emerald-700 shadow-sm shadow-emerald-600/20 focus-visible:ring-emerald-200',
  }
  const sizes = { sm: 'h-8 px-3 text-[13px] gap-1.5', md: 'h-10 px-4 text-sm gap-2', lg: 'h-11 px-5 text-[15px] gap-2' }
  return (
    <button
      className={clsx('inline-flex shrink-0 items-center justify-center whitespace-nowrap rounded-xl font-semibold transition-all',
        'outline-none focus-visible:ring-4 disabled:pointer-events-none disabled:opacity-50 active:scale-[.98]',
        styles[variant], sizes[size], className)}
      disabled={loading || props.disabled}
      {...props}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : Icon ? <Icon className="size-4" strokeWidth={2.2} /> : null}
      {children}
    </button>
  )
}

export function Card({ className, children, ...props }) {
  return <div className={clsx('card', className)} {...props}>{children}</div>
}

export function CardHeader({ title, description, actions, className }) {
  return (
    <div className={clsx('flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4', className)}>
      <div>
        <h3 className="text-[15px] font-bold text-slate-900">{title}</h3>
        {description && <p className="mt-0.5 text-[13px] text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

const STATUS = {
  draft: ['bg-slate-100 text-slate-600 ring-slate-200', 'bg-slate-400', 'Draft'],
  scheduled: ['bg-sky-50 text-sky-700 ring-sky-200', 'bg-sky-500', 'Scheduled'],
  running: ['bg-brand-50 text-brand-700 ring-brand-200', 'bg-brand-500 animate-pulse', 'Running'],
  paused: ['bg-amber-50 text-amber-700 ring-amber-200', 'bg-amber-500', 'Paused'],
  completed: ['bg-emerald-50 text-emerald-700 ring-emerald-200', 'bg-emerald-500', 'Completed'],
  failed: ['bg-rose-50 text-rose-700 ring-rose-200', 'bg-rose-500', 'Failed'],
  cancelled: ['bg-slate-100 text-slate-500 ring-slate-200', 'bg-slate-400', 'Cancelled'],
  pending: ['bg-slate-100 text-slate-600 ring-slate-200', 'bg-slate-400', 'Pending'],
  sending: ['bg-brand-50 text-brand-700 ring-brand-200', 'bg-brand-500 animate-pulse', 'Sending'],
  sent: ['bg-emerald-50 text-emerald-700 ring-emerald-200', 'bg-emerald-500', 'Sent'],
  retrying: ['bg-amber-50 text-amber-700 ring-amber-200', 'bg-amber-500', 'Retrying'],
  test: ['bg-violet-50 text-violet-700 ring-violet-200', 'bg-violet-500', 'Test'],
}

export function StatusBadge({ status, className }) {
  const [cls, dot, label] = STATUS[status] || STATUS.draft
  return (
    <span className={clsx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset', cls, className)}>
      <span className={clsx('size-1.5 rounded-full', dot)} />
      {label}
    </span>
  )
}

export function ProgressBar({ value = 0, active, tone = 'brand', className, size = 'md' }) {
  const tones = { brand: 'bg-brand-600', emerald: 'bg-emerald-500', amber: 'bg-amber-500', rose: 'bg-rose-500' }
  return (
    <div className={clsx('w-full overflow-hidden rounded-full bg-slate-100', size === 'sm' ? 'h-1.5' : 'h-2.5', className)}>
      <div className={clsx('h-full rounded-full transition-[width] duration-700 ease-out', tones[tone], active && 'progress-active')}
        style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
    </div>
  )
}

export function Spinner({ className }) {
  return <Loader2 className={clsx('size-5 animate-spin text-brand-600', className)} />
}

export function PageLoader() {
  return <div className="flex h-64 items-center justify-center"><Spinner className="size-7" /></div>
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      {Icon && (
        <div className="mb-4 grid size-12 place-items-center rounded-2xl bg-brand-50 text-brand-600 ring-1 ring-brand-100">
          <Icon className="size-6" />
        </div>
      )}
      <h3 className="text-[15px] font-bold text-slate-900">{title}</h3>
      {description && <p className="mt-1 max-w-sm text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className="rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 text-sm text-rose-700">
      <p className="font-semibold">Something went wrong</p>
      <p className="mt-0.5">{error?.message || String(error)}</p>
      {onRetry && <Button variant="secondary" size="sm" className="mt-3" onClick={() => onRetry()}>Try again</Button>}
    </div>
  )
}

export function PageHeader({ title, description, actions, back }) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4 animate-fade-up">
      <div className="min-w-0">
        {back}
        <h1 className="truncate text-2xl font-extrabold tracking-tight text-slate-900 sm:text-[28px]">{title}</h1>
        {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Field({ label, hint, error, children, className, required }) {
  return (
    <div className={className}>
      {label && <label className="label">{label}{required && <span className="text-rose-500"> *</span>}</label>}
      {children}
      {error ? <p className="mt-1.5 text-xs font-medium text-rose-600">{error}</p> : hint ? <p className="hint">{hint}</p> : null}
    </div>
  )
}

export function Modal({ open, onClose, title, description, children, footer, size = 'md' }) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && onClose?.()
    document.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = prev }
  }, [open, onClose])
  if (!open) return null
  const widths = { sm: 'max-w-md', md: 'max-w-lg', lg: 'max-w-3xl', xl: 'max-w-5xl' }
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-6" role="dialog" aria-modal="true">
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-[2px]" onClick={onClose} />
      <div className={clsx('relative flex max-h-[92vh] w-full flex-col rounded-t-3xl bg-white shadow-pop sm:rounded-3xl animate-fade-up', widths[size])}>
        <div className="flex items-start justify-between gap-4 px-6 pt-5 pb-3">
          <div>
            <h2 className="text-lg font-bold text-slate-900">{title}</h2>
            {description && <p className="mt-0.5 text-sm text-slate-500">{description}</p>}
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600" aria-label="Close">
            <X className="size-5" />
          </button>
        </div>
        <div className="overflow-y-auto px-6 pb-5">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 px-6 py-4">{footer}</div>}
      </div>
    </div>,
    document.body,
  )
}

export function ConfirmDialog({ open, onClose, onConfirm, title, description, confirmLabel = 'Confirm', tone = 'danger' }) {
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    try { await onConfirm() ; onClose() } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={title} size="sm"
      footer={<>
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant={tone} loading={busy} onClick={run}>{confirmLabel}</Button>
      </>}>
      <p className="text-sm text-slate-600">{description}</p>
    </Modal>
  )
}

export function Pagination({ page, perPage, total, onChange }) {
  const pages = Math.max(1, Math.ceil(total / perPage))
  if (total === 0) return null
  const from = (page - 1) * perPage + 1
  const to = Math.min(total, page * perPage)
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-4 py-3 text-sm text-slate-500">
      <span>Showing <b className="font-semibold text-slate-700">{from}–{to}</b> of <b className="font-semibold text-slate-700">{total.toLocaleString()}</b></span>
      <div className="flex items-center gap-1">
        <Button variant="ghost" size="sm" icon={ChevronLeft} disabled={page <= 1} onClick={() => onChange(page - 1)}>Prev</Button>
        <span className="px-2 text-[13px] font-semibold text-slate-600">{page} / {pages}</span>
        <Button variant="ghost" size="sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>
          Next <ChevronRight className="size-4" />
        </Button>
      </div>
    </div>
  )
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="mb-6 flex gap-1 overflow-x-auto rounded-2xl border border-slate-200 bg-white p-1 shadow-xs sm:inline-flex">
      {tabs.map((t) => (
        <button key={t.value} onClick={() => onChange(t.value)}
          className={clsx('flex items-center gap-2 whitespace-nowrap rounded-xl px-4 py-2 text-sm font-semibold transition',
            value === t.value ? 'bg-slate-900 text-white shadow-sm' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-800')}>
          {t.icon && <t.icon className="size-4" />}
          {t.label}
          {t.count !== undefined && (
            <span className={clsx('rounded-full px-1.5 text-[11px]', value === t.value ? 'bg-white/20' : 'bg-slate-100 text-slate-500')}>{t.count}</span>
          )}
        </button>
      ))}
    </div>
  )
}

export function Select({ className, children, ...props }) {
  return (
    <select className={clsx('input appearance-none bg-[length:16px] bg-[right_0.75rem_center] bg-no-repeat pr-9', className)}
      style={{ backgroundImage: "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2394a3b8' stroke-width='2'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")" }}
      {...props}>
      {children}
    </select>
  )
}
