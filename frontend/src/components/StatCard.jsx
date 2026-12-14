import clsx from 'clsx'

const TONES = {
  brand: 'bg-brand-50 text-brand-600 ring-brand-100',
  emerald: 'bg-emerald-50 text-emerald-600 ring-emerald-100',
  rose: 'bg-rose-50 text-rose-600 ring-rose-100',
  amber: 'bg-amber-50 text-amber-600 ring-amber-100',
  sky: 'bg-sky-50 text-sky-600 ring-sky-100',
  slate: 'bg-slate-100 text-slate-600 ring-slate-200',
}

export default function StatCard({ label, value, icon: Icon, tone = 'brand', sub, delay = 0 }) {
  return (
    <div className="card p-5 animate-fade-up" style={{ animationDelay: `${delay}ms` }}>
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-semibold text-slate-500">{label}</span>
        <span className={clsx('grid size-9 place-items-center rounded-xl ring-1', TONES[tone])}><Icon className="size-[18px]" /></span>
      </div>
      <div className="mt-3 text-[28px] leading-none font-extrabold tracking-tight text-slate-900 tabular-nums">{value}</div>
      {sub && <div className="mt-2 text-xs text-slate-500">{sub}</div>}
    </div>
  )
}
