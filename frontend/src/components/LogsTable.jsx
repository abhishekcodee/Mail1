import { useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { fmtDate } from '../services/format'
import { StatusBadge } from './ui'

export default function LogsTable({ items, showCampaign = true }) {
  const [open, setOpen] = useState(null)
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px]">
        <thead className="table-head border-b border-slate-100">
          <tr>{showCampaign && <th>Campaign</th>}<th>Recipient</th><th>Subject</th><th>Date</th><th>Time</th><th>Status</th><th>Retries</th><th>Error</th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((l) => {
            const d = new Date(l.created_at)
            return (
              <tr key={l.id} className="table-row align-top hover:bg-slate-50/60">
                {showCampaign && <td className="max-w-[160px] truncate text-slate-500">{l.campaign_name || (l.campaign_id ? `#${l.campaign_id}` : '—')}</td>}
                <td className="font-semibold text-slate-900">{l.recipient_email}</td>
                <td className="max-w-[220px] truncate text-slate-600" title={l.subject}>{l.subject}</td>
                <td className="whitespace-nowrap text-slate-500">{fmtDate(l.created_at, { time: false })}</td>
                <td className="whitespace-nowrap tabular-nums text-slate-500">{d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</td>
                <td><StatusBadge status={l.status} /></td>
                <td className="tabular-nums">{l.retry_count}</td>
                <td className="max-w-[280px]">
                  {l.error_message ? (
                    <button onClick={() => setOpen(open === l.id ? null : l.id)} className="group flex w-full items-start gap-1 text-left text-xs text-rose-700">
                      <span className={open === l.id ? 'whitespace-pre-wrap break-words' : 'truncate'}>{l.error_message}</span>
                      <ChevronDown className={`size-3.5 shrink-0 transition ${open === l.id ? 'rotate-180' : ''}`} />
                    </button>
                  ) : <span className="text-slate-300">—</span>}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
