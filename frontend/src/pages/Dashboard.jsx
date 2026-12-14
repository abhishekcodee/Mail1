import { Link } from 'react-router-dom'
import { Activity, AlertTriangle, ArrowRight, CheckCircle2, Clock, Inbox, Layers, Plus, Send, Users, XCircle } from 'lucide-react'
import { api } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { fmtNumber, timeAgo } from '../services/format'
import { Button, Card, CardHeader, EmptyState, ErrorState, PageHeader, PageLoader, ProgressBar, StatusBadge } from '../components/ui'
import StatCard from '../components/StatCard'
import DeliveryChart from '../components/charts/DeliveryChart'

export default function Dashboard() {
  const { data, error, loading, reload } = useAsync(() => api.dashboard(), [], { interval: 8000 })
  if (loading && !data) return <PageLoader />
  if (error && !data) return <ErrorState error={error} onRetry={reload} />
  const t = data.totals
  const q = data.quota
  const quotaPct = q.daily_limit ? Math.min(100, (q.sent_last_24h * 100) / q.daily_limit) : 0

  return (
    <>
      <PageHeader title="Dashboard" description="Delivery overview across all your campaigns."
        actions={<Link to="/campaigns/new"><Button icon={Plus}>New campaign</Button></Link>} />

      {!q.smtp_configured && (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4 animate-fade-up">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 size-5 shrink-0 text-amber-600" />
            <div>
              <p className="text-sm font-bold text-amber-900">Connect your email account</p>
              <p className="text-[13px] text-amber-800">Add your Gmail SMTP settings and an App Password before starting a campaign.</p>
            </div>
          </div>
          <Link to="/settings/smtp"><Button variant="secondary" size="sm">Configure SMTP</Button></Link>
        </div>
      )}

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Campaigns" value={fmtNumber(t.campaigns)} icon={Layers} tone="slate" />
        <StatCard label="Recipients" value={fmtNumber(t.recipients)} icon={Users} tone="sky" delay={40} />
        <StatCard label="Emails sent" value={fmtNumber(t.sent)} icon={CheckCircle2} tone="emerald" delay={80} />
        <StatCard label="Failed" value={fmtNumber(t.failed)} icon={XCircle} tone="rose" delay={120} />
        <StatCard label="Pending" value={fmtNumber(t.pending)} icon={Clock} tone="amber" delay={160} />
        <StatCard label="Active campaigns" value={fmtNumber(t.active_campaigns)} icon={Activity} tone="brand" delay={200} />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Email delivery" description="Sent and failed emails over the last 14 days" />
          <div className="p-5"><DeliveryChart data={data.daily} /></div>
        </Card>

        <Card>
          <CardHeader title="Sending quota" description="Rolling 24-hour window" />
          <div className="p-5">
            <div className="flex items-end justify-between">
              <span className="text-3xl font-extrabold tracking-tight tabular-nums text-slate-900">{fmtNumber(q.sent_last_24h)}</span>
              <span className="text-sm text-slate-500">of {q.daily_limit ? fmtNumber(q.daily_limit) : '∞'} / day</span>
            </div>
            <ProgressBar className="mt-3" value={quotaPct} tone={quotaPct > 90 ? 'rose' : quotaPct > 70 ? 'amber' : 'brand'} />
            <p className="mt-4 text-[13px] leading-relaxed text-slate-500">
              Gmail allows about 500 emails per day on personal accounts (2,000 on Google Workspace). Campaigns pause automatically at your limit and continue when the window allows.
            </p>
            <div className="mt-5 grid grid-cols-2 gap-3 text-center">
              {Object.entries(data.campaigns_by_status).filter(([, n]) => n > 0).slice(0, 6).map(([s, n]) => (
                <div key={s} className="rounded-xl bg-slate-50 px-3 py-2.5">
                  <div className="text-lg font-extrabold tabular-nums text-slate-900">{n}</div>
                  <StatusBadge status={s} className="mt-1" />
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Campaign progress" description="Running, scheduled and paused campaigns"
            actions={<Link to="/campaigns" className="text-[13px] font-semibold text-brand-600 hover:text-brand-700">View all</Link>} />
          {data.active_campaigns.length === 0 ? (
            <EmptyState icon={Send} title="No active campaigns" description="Start a campaign to watch its sending progress here in real time." />
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.active_campaigns.map((c) => (
                <li key={c.id}>
                  <Link to={`/campaigns/${c.id}`} className="block px-5 py-4 transition hover:bg-slate-50/70">
                    <div className="mb-2.5 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="truncate font-semibold text-slate-900">{c.name}</div>
                        <div className="truncate text-xs text-slate-500">{c.subject || 'No subject'}</div>
                      </div>
                      <StatusBadge status={c.status} />
                    </div>
                    <ProgressBar value={c.stats.progress} active={c.status === 'running'} tone={c.status === 'paused' ? 'amber' : 'brand'} />
                    <div className="mt-2 flex justify-between text-xs text-slate-500">
                      <span><b className="text-slate-700">{fmtNumber(c.stats.sent)}</b> sent · {fmtNumber(c.stats.failed)} failed · {fmtNumber(c.stats.pending)} pending</span>
                      <span className="font-semibold text-slate-700">{c.stats.progress}%</span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <CardHeader title="Recent activity" actions={<Link to="/logs" className="text-[13px] font-semibold text-brand-600 hover:text-brand-700">All logs</Link>} />
          {data.recent_activity.length === 0 ? (
            <EmptyState icon={Inbox} title="No emails yet" description="Delivery events will appear here." />
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.recent_activity.map((l) => (
                <li key={l.id} className="flex items-center gap-3 px-5 py-3">
                  <StatusDot status={l.status} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[13px] font-semibold text-slate-800">{l.recipient_email}</div>
                    <div className="truncate text-xs text-slate-500">{l.error_message || l.campaign_name || l.subject}</div>
                  </div>
                  <span className="shrink-0 text-[11px] text-slate-400">{timeAgo(l.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader title="Campaign history" description="Your most recently created campaigns" />
        {data.recent_campaigns.length === 0 ? (
          <EmptyState icon={Layers} title="No campaigns yet" description="Create your first campaign, upload a list and send."
            action={<Link to="/campaigns/new"><Button icon={Plus}>Create campaign</Button></Link>} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px]">
              <thead className="table-head border-b border-slate-100"><tr><th>Campaign</th><th>Status</th><th>Recipients</th><th>Delivered</th><th>Created</th><th /></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_campaigns.map((c) => (
                  <tr key={c.id} className="table-row hover:bg-slate-50/60">
                    <td><Link to={`/campaigns/${c.id}`} className="font-semibold text-slate-900 hover:text-brand-600">{c.name}</Link></td>
                    <td><StatusBadge status={c.status} /></td>
                    <td className="tabular-nums">{fmtNumber(c.stats.total)}</td>
                    <td className="tabular-nums">{fmtNumber(c.stats.sent)} <span className="text-slate-400">/ {fmtNumber(c.stats.failed)} failed</span></td>
                    <td className="text-slate-500">{timeAgo(c.created_at)}</td>
                    <td className="text-right"><Link to={`/campaigns/${c.id}`} className="inline-flex text-slate-400 hover:text-brand-600"><ArrowRight className="size-4" /></Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}

function StatusDot({ status }) {
  const map = { sent: ['bg-emerald-50 text-emerald-600', CheckCircle2], failed: ['bg-rose-50 text-rose-600', XCircle],
    retrying: ['bg-amber-50 text-amber-600', Clock], test: ['bg-violet-50 text-violet-600', Send] }
  const [cls, Icon] = map[status] || map.sent
  return <span className={`grid size-8 shrink-0 place-items-center rounded-full ${cls}`} title={status}><Icon className="size-4" /></span>
}
