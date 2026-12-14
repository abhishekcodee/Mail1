import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Copy, MoreHorizontal, Pause, Play, Plus, Search, Send, Trash2, Eye, Pencil, Square } from 'lucide-react'
import { api } from '../services/api'
import { useAsync, useDebounced } from '../hooks/useAsync'
import { useCampaignActions } from '../hooks/useCampaignActions'
import { fmtNumber, timeAgo } from '../services/format'
import { Button, Card, EmptyState, ErrorState, PageHeader, Pagination, ProgressBar, Spinner, StatusBadge } from '../components/ui'

const FILTERS = ['all', 'draft', 'scheduled', 'running', 'paused', 'completed', 'failed', 'cancelled']

export default function Campaigns() {
  const [status, setStatus] = useState('all')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const q = useDebounced(search)
  useEffect(() => setPage(1), [status, q])
  const { data, error, loading, reload } = useAsync(
    () => api.campaigns({ status: status === 'all' ? '' : status, search: q, page, per_page: 15 }),
    [status, q, page], { interval: 6000 })
  const { actions, dialogs } = useCampaignActions(() => reload({ silent: true }))

  return (
    <>
      <PageHeader title="Campaigns" description="Create, launch and monitor your email campaigns."
        actions={<Link to="/campaigns/new"><Button icon={Plus}>New campaign</Button></Link>} />

      <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex gap-1 overflow-x-auto rounded-2xl border border-slate-200 bg-white p-1 shadow-xs">
          {FILTERS.map((f) => (
            <button key={f} onClick={() => setStatus(f)}
              className={`whitespace-nowrap rounded-xl px-3.5 py-1.5 text-[13px] font-semibold capitalize transition ${status === f ? 'bg-slate-900 text-white' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-800'}`}>
              {f}
            </button>
          ))}
        </div>
        <div className="relative lg:w-72">
          <Search className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-slate-400" />
          <input className="input pl-10" placeholder="Search name or subject…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
      </div>

      <Card className="overflow-visible">
        {error && !data ? <div className="p-5"><ErrorState error={error} onRetry={reload} /></div>
          : loading && !data ? <div className="grid h-60 place-items-center"><Spinner /></div>
          : data.items.length === 0 ? (
            <EmptyState icon={Send} title={q || status !== 'all' ? 'No matching campaigns' : 'No campaigns yet'}
              description={q || status !== 'all' ? 'Try another filter or search term.' : 'Create a campaign, upload your recipient list and send it.'}
              action={!q && status === 'all' && <Link to="/campaigns/new"><Button icon={Plus}>Create campaign</Button></Link>} />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[820px]">
                  <thead className="table-head border-b border-slate-100">
                    <tr><th>Campaign</th><th>Status</th><th className="w-56">Progress</th><th>Recipients</th><th>Sent</th><th>Failed</th><th>Created</th><th /></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.items.map((c) => (
                      <tr key={c.id} className="table-row hover:bg-slate-50/60">
                        <td className="max-w-[260px]">
                          <Link to={`/campaigns/${c.id}`} className="block truncate font-semibold text-slate-900 hover:text-brand-600">{c.name}</Link>
                          <div className="truncate text-xs text-slate-500">{c.subject || 'No subject yet'}</div>
                        </td>
                        <td><StatusBadge status={c.status} /></td>
                        <td>
                          <div className="flex items-center gap-2.5">
                            <ProgressBar size="sm" value={c.stats.progress} active={c.status === 'running'} tone={c.status === 'paused' ? 'amber' : c.status === 'failed' ? 'rose' : 'brand'} />
                            <span className="w-11 text-right text-xs font-semibold tabular-nums text-slate-600">{Math.round(c.stats.progress)}%</span>
                          </div>
                        </td>
                        <td className="tabular-nums">{fmtNumber(c.stats.total)}</td>
                        <td className="tabular-nums text-emerald-700">{fmtNumber(c.stats.sent)}</td>
                        <td className="tabular-nums text-rose-600">{fmtNumber(c.stats.failed)}</td>
                        <td className="whitespace-nowrap text-slate-500">{timeAgo(c.created_at)}</td>
                        <td className="text-right"><RowMenu campaign={c} actions={actions} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} perPage={data.per_page} total={data.total} onChange={setPage} />
            </>
          )}
      </Card>
      {dialogs}
    </>
  )
}

function RowMenu({ campaign: c, actions }) {
  const [open, setOpen] = useState(null) // {top, right} in viewport px
  const ref = useRef(null)
  const navigate = useNavigate()
  useEffect(() => {
    if (!open) return
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(null) }
    const hide = () => setOpen(null)
    document.addEventListener('mousedown', close)
    window.addEventListener('scroll', hide, true)
    window.addEventListener('resize', hide)
    return () => {
      document.removeEventListener('mousedown', close)
      window.removeEventListener('scroll', hide, true)
      window.removeEventListener('resize', hide)
    }
  }, [open])
  const items = [
    { label: 'View details', icon: Eye, onClick: () => navigate(`/campaigns/${c.id}`) },
    ['draft', 'scheduled', 'paused'].includes(c.status) && { label: 'Edit', icon: Pencil, onClick: () => navigate(`/campaigns/${c.id}/edit`) },
    ['draft', 'failed'].includes(c.status) && { label: 'Start', icon: Play, onClick: () => actions.start(c) },
    ['running', 'scheduled'].includes(c.status) && { label: 'Pause', icon: Pause, onClick: () => actions.pause(c) },
    c.status === 'paused' && { label: 'Resume', icon: Play, onClick: () => actions.resume(c) },
    ['running', 'paused', 'scheduled'].includes(c.status) && { label: 'Stop', icon: Square, onClick: () => actions.stop(c), danger: true },
    { label: 'Duplicate', icon: Copy, onClick: () => actions.duplicate(c) },
    c.status !== 'running' && { label: 'Delete', icon: Trash2, onClick: () => actions.remove(c), danger: true },
  ].filter(Boolean)
  return (
    <div className="relative inline-block" ref={ref}>
      <button onClick={(e) => {
        if (open) return setOpen(null)
        const r = e.currentTarget.getBoundingClientRect()
        const menuH = items.length * 36 + 10
        const top = r.bottom + menuH > window.innerHeight ? r.top - menuH - 4 : r.bottom + 4
        setOpen({ top, right: window.innerWidth - r.right })
      }} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label="Actions">
        <MoreHorizontal className="size-5" />
      </button>
      {open && (
        <div style={{ top: open.top, right: open.right }} className="fixed z-40 w-44 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 text-left shadow-pop animate-fade-up">
          {items.map((it) => (
            <button key={it.label} onClick={() => { setOpen(null); it.onClick() }}
              className={`flex w-full items-center gap-2.5 px-3.5 py-2 text-[13px] font-medium ${it.danger ? 'text-rose-600 hover:bg-rose-50' : 'text-slate-700 hover:bg-slate-50'}`}>
              <it.icon className="size-4" /> {it.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
