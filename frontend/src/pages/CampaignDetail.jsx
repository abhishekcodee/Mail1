import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { Activity, AlertTriangle, ArrowLeft, CalendarClock, CheckCircle2, Clock, Download, FileText, Inbox, LayoutGrid, Search, Trash2, Users, XCircle } from 'lucide-react'
import { api } from '../services/api'
import { useAsync, useDebounced } from '../hooks/useAsync'
import { useCampaignActions } from '../hooks/useCampaignActions'
import { eta, fmtDate, fmtNumber } from '../services/format'
import { Button, Card, CardHeader, ConfirmDialog, EmptyState, ErrorState, PageHeader, PageLoader, Pagination, ProgressBar, Select, Spinner, StatusBadge, Tabs } from '../components/ui'
import CampaignActionButtons from '../components/CampaignActionButtons'
import RecipientUploader from '../components/RecipientUploader'
import EmailPreview from '../components/EmailPreview'
import LogsTable from '../components/LogsTable'
import StatCard from '../components/StatCard'

export default function CampaignDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'overview'
  const setTab = (t) => setParams(t === 'overview' ? {} : { tab: t }, { replace: true })
  const [live, setLive] = useState(false)
  const { data: c, error, loading, reload, setData } = useAsync(() => api.campaign(id), [id], { interval: live ? 3000 : 15000 })
  useEffect(() => { setLive(['running', 'scheduled'].includes(c?.status)) }, [c?.status])
  const [recipientsKey, setRecipientsKey] = useState(0)
  const { actions, dialogs, busy } = useCampaignActions((res) => {
    if (res && res.id === Number(id)) setData(res)
    else if (res?.campaign) setData(res.campaign)
    else reload({ silent: true })
    setRecipientsKey((k) => k + 1)
  })

  if (loading && !c) return <PageLoader />
  if (error && !c) return <ErrorState error={error} onRetry={reload} />

  const s = c.stats
  const delay = c.settings?.send_delay_seconds

  return (
    <>
      <PageHeader
        back={<Link to="/campaigns" className="mb-2 inline-flex items-center gap-1.5 text-[13px] font-semibold text-slate-500 hover:text-slate-800"><ArrowLeft className="size-4" /> Campaigns</Link>}
        title={<span className="flex items-center gap-3">{c.name} <StatusBadge status={c.status} className="text-[13px]" /></span>}
        description={c.subject ? `Subject: ${c.subject}` : 'No subject yet'}
        actions={<CampaignActionButtons campaign={c} actions={actions} busy={busy} onDeleted={() => navigate('/campaigns')} />} />

      {c.status_message && (
        <div className={`mb-6 flex items-start gap-3 rounded-2xl border px-5 py-3.5 text-[13px] ${['failed'].includes(c.status) ? 'border-rose-200 bg-rose-50 text-rose-800' : 'border-slate-200 bg-white text-slate-700'}`}>
          {c.status === 'failed' ? <AlertTriangle className="mt-0.5 size-4 shrink-0" /> : <Activity className="mt-0.5 size-4 shrink-0 text-brand-600" />}
          <span>{c.status_message}</span>
        </div>
      )}

      <Tabs value={tab} onChange={setTab} tabs={[
        { value: 'overview', label: 'Overview', icon: LayoutGrid },
        { value: 'recipients', label: 'Recipients', icon: Users, count: s.total },
        { value: 'content', label: 'Content', icon: FileText },
        { value: 'activity', label: 'Activity', icon: Activity },
      ]} />

      {tab === 'overview' && <Overview c={c} delay={delay} onTab={setTab} />}
      {tab === 'recipients' && <Recipients key={recipientsKey} c={c} onChanged={() => reload({ silent: true })} />}
      {tab === 'content' && (
        <div className="max-w-3xl"><EmailPreview senderName={c.sender_name} senderEmail={c.sender_email} subject={c.subject} html={c.body_html} /></div>
      )}
      {tab === 'activity' && <CampaignActivity c={c} live={live} />}
      {dialogs}
    </>
  )
}

function Overview({ c, delay, onTab }) {
  const s = c.stats
  const remaining = eta(s.pending, delay)
  return (
    <div className="space-y-6">
      <Card className="p-6">
        <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="text-[13px] font-semibold text-slate-500">Sending progress</div>
            <div className="mt-1 text-4xl font-extrabold tracking-tight tabular-nums text-slate-900">{s.progress}%</div>
          </div>
          <div className="text-right text-[13px] text-slate-500">
            {fmtNumber(s.sent + s.failed)} of {fmtNumber(s.total)} processed
            {c.status === 'running' && remaining && <div className="font-semibold text-slate-700">≈ {remaining} remaining</div>}
          </div>
        </div>
        <ProgressBar value={s.progress} active={c.status === 'running'} tone={c.status === 'paused' ? 'amber' : c.status === 'failed' ? 'rose' : 'brand'} />
        {s.total === 0 && (
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-brand-50 px-4 py-3 text-[13px] text-brand-900">
            This campaign has no recipients yet.
            <Button size="sm" onClick={() => onTab('recipients')}>Add recipients</Button>
          </div>
        )}
      </Card>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Recipients" value={fmtNumber(s.total)} icon={Users} tone="sky" />
        <StatCard label="Sent" value={fmtNumber(s.sent)} icon={CheckCircle2} tone="emerald" />
        <StatCard label="Failed" value={fmtNumber(s.failed)} icon={XCircle} tone="rose" />
        <StatCard label="Pending" value={fmtNumber(s.pending)} icon={Clock} tone="amber" />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Timeline" />
          <dl className="divide-y divide-slate-100 text-sm">
            {[['Created', c.created_at], ['Scheduled for', c.scheduled_at], ['Started', c.started_at], ['Finished', c.completed_at], ['Last updated', c.updated_at]].map(([k, v]) => (
              <div key={k} className="flex justify-between px-5 py-3"><dt className="text-slate-500">{k}</dt><dd className="font-medium text-slate-800">{fmtDate(v)}</dd></div>
            ))}
          </dl>
        </Card>
        <Card>
          <CardHeader title="Sender & settings" />
          <dl className="divide-y divide-slate-100 text-sm">
            {[
              ['From', c.sender_name || c.sender_email ? `${c.sender_name || ''} <${c.sender_email || 'SMTP default'}>` : 'SMTP default sender'],
              ['Reply-to', c.reply_to || '—'],
              ['Delay between emails', `${c.settings?.send_delay_seconds ?? '—'} s`],
              ['Retries (temporary errors)', c.settings?.max_retries ?? '—'],
              ['First retry after', `${c.settings?.retry_backoff_seconds ?? '—'} s`],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 px-5 py-3"><dt className="shrink-0 text-slate-500">{k}</dt><dd className="truncate font-medium text-slate-800">{v}</dd></div>
            ))}
          </dl>
        </Card>
      </div>
      {c.status === 'scheduled' && (
        <div className="flex items-center gap-3 rounded-2xl border border-sky-200 bg-sky-50 px-5 py-4 text-sm text-sky-900">
          <CalendarClock className="size-5" /> Scheduled to start {fmtDate(c.scheduled_at)}.
        </div>
      )}
    </div>
  )
}

function Recipients({ c, onChanged }) {
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [clearOpen, setClearOpen] = useState(false)
  const q = useDebounced(search)
  useEffect(() => setPage(1), [status, q])
  const { data, loading, reload } = useAsync(() => api.recipients(c.id, { status, search: q, page, per_page: 50 }), [c.id, status, q, page],
    { interval: c.status === 'running' ? 4000 : 0 })
  const editable = ['draft', 'scheduled', 'paused'].includes(c.status)
  const refresh = () => { reload({ silent: true }); onChanged() }

  const remove = async (r) => {
    try { await api.removeRecipient(c.id, r.id); toast.success(`${r.email} removed.`); refresh() }
    catch (e) { toast.error(e.message) }
  }
  const exportAs = async (fmt) => {
    try { await api.exportRecipients(c.id, fmt) } catch (e) { toast.error(e.message) }
  }

  return (
    <div className="space-y-6">
      {editable ? (
        <RecipientUploader campaignId={c.id} onImported={refresh} />
      ) : (
        <div className="rounded-2xl border border-slate-200 bg-white px-5 py-3.5 text-[13px] text-slate-600">
          Recipients can be added while the campaign is a draft, scheduled or paused.
        </div>
      )}
      <Card>
        <CardHeader title="Recipient list" description={`${fmtNumber(c.stats.total)} recipients in this campaign`}
          actions={<>
            <Button size="sm" variant="secondary" icon={Download} onClick={() => exportAs('xlsx')}>Excel</Button>
            <Button size="sm" variant="secondary" icon={Download} onClick={() => exportAs('csv')}>CSV</Button>
            {editable && c.stats.pending > 0 && <Button size="sm" variant="danger-ghost" icon={Trash2} onClick={() => setClearOpen(true)}>Clear pending</Button>}
          </>} />
        <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-10" placeholder="Search email or name…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <Select className="sm:w-44" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option><option value="pending">Pending</option><option value="sending">Sending</option>
            <option value="sent">Sent</option><option value="failed">Failed</option>
          </Select>
        </div>
        {loading && !data ? <div className="grid h-40 place-items-center"><Spinner /></div> : !data?.items.length ? (
          <EmptyState icon={Users} title={q || status ? 'No matching recipients' : 'No recipients yet'} description={q || status ? 'Try a different search or filter.' : 'Upload an Excel/CSV file or paste addresses above.'} />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px]">
                <thead className="table-head border-b border-slate-100"><tr><th>Email</th><th>Name</th><th>Status</th><th>Attempts</th><th>Sent at</th><th>Last error</th><th /></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((r) => (
                    <tr key={r.id} className="table-row hover:bg-slate-50/60">
                      <td className="font-semibold text-slate-900">{r.email}</td>
                      <td className="text-slate-500">{r.name || '—'}</td>
                      <td><StatusBadge status={r.status} /></td>
                      <td className="tabular-nums">{r.attempts}</td>
                      <td className="whitespace-nowrap text-slate-500">{fmtDate(r.sent_at)}</td>
                      <td className="max-w-[260px] truncate text-xs text-rose-700" title={r.last_error || ''}>{r.last_error || ''}</td>
                      <td className="w-10 text-right">
                        {editable && ['pending', 'failed'].includes(r.status) && (
                          <button onClick={() => remove(r)} title="Remove recipient" className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"><Trash2 className="size-4" /></button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} perPage={data.per_page} total={data.total} onChange={setPage} />
          </>
        )}
      </Card>
      <ConfirmDialog open={clearOpen} onClose={() => setClearOpen(false)} title="Remove all pending recipients?" confirmLabel="Remove"
        description="All recipients who have not been emailed yet will be removed from this campaign. Sent and failed recipients are kept."
        onConfirm={async () => { const r = await api.clearRecipients(c.id); toast.success(`${r.removed} recipients removed.`); refresh() }} />
    </div>
  )
}

function CampaignActivity({ c, live }) {
  const [page, setPage] = useState(1)
  const { data, loading } = useAsync(() => api.logs({ campaign_id: c.id, page, per_page: 25 }), [c.id, page], { interval: live ? 4000 : 0 })
  const exportAs = async (fmt) => { try { await api.exportLogs({ campaign_id: c.id }, fmt) } catch (e) { toast.error(e.message) } }
  return (
    <Card>
      <CardHeader title="Delivery log" description="Every send attempt for this campaign"
        actions={<><Button size="sm" variant="secondary" icon={Download} onClick={() => exportAs('xlsx')}>Excel</Button><Button size="sm" variant="secondary" icon={Download} onClick={() => exportAs('csv')}>CSV</Button></>} />
      {loading && !data ? <div className="grid h-40 place-items-center"><Spinner /></div> : !data?.items.length ? (
        <EmptyState icon={Inbox} title="No activity yet" description="Send attempts appear here as soon as the campaign starts." />
      ) : (<>
        <LogsTable items={data.items} showCampaign={false} />
        <Pagination page={page} perPage={data.per_page} total={data.total} onChange={setPage} />
      </>)}
    </Card>
  )
}
