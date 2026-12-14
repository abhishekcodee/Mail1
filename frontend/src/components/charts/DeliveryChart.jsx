import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Table2, BarChart3 } from 'lucide-react'

// Palette validated with the dataviz validator (light surface): sent #4f46e5, failed #e11d48.
const SERIES = [
  { key: 'sent', label: 'Sent', color: '#4f46e5' },
  { key: 'failed', label: 'Failed', color: '#e11d48' },
]

const day = (d) => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-[13px] shadow-pop">
      <div className="mb-1.5 font-bold text-slate-900">{day(label)}</div>
      {SERIES.map((s) => {
        const v = payload.find((p) => p.dataKey === s.key)?.value ?? 0
        return (
          <div key={s.key} className="flex items-center justify-between gap-6 text-slate-600">
            <span className="flex items-center gap-2"><span className="size-2.5 rounded-sm" style={{ background: s.color }} />{s.label}</span>
            <span className="font-semibold tabular-nums text-slate-900">{v.toLocaleString()}</span>
          </div>
        )
      })}
    </div>
  )
}

export default function DeliveryChart({ data }) {
  const [table, setTable] = useState(false)
  const totals = SERIES.map((s) => data.reduce((a, d) => a + d[s.key], 0))
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-5">
          {SERIES.map((s, i) => (
            <div key={s.key} className="flex items-center gap-2 text-[13px] text-slate-600">
              <span className="size-2.5 rounded-sm" style={{ background: s.color }} />
              {s.label} <span className="font-bold tabular-nums text-slate-900">{totals[i].toLocaleString()}</span>
            </div>
          ))}
        </div>
        <button onClick={() => setTable((t) => !t)} className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-semibold text-slate-500 hover:bg-slate-100 hover:text-slate-700">
          {table ? <><BarChart3 className="size-3.5" /> Chart</> : <><Table2 className="size-3.5" /> Table</>}
        </button>
      </div>
      {table ? (
        <div className="max-h-64 overflow-auto rounded-xl border border-slate-100">
          <table className="w-full text-sm">
            <thead className="table-head bg-slate-50"><tr><th>Date</th><th className="!text-right">Sent</th><th className="!text-right">Failed</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {[...data].reverse().map((d) => (
                <tr key={d.date} className="table-row"><td>{day(d.date)}</td><td className="text-right tabular-nums">{d.sent}</td><td className="text-right tabular-nums">{d.failed}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 4, right: 4, left: -16, bottom: 0 }} barCategoryGap="28%">
              <CartesianGrid vertical={false} stroke="#eef2f6" />
              <XAxis dataKey="date" tickFormatter={day} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: '#94a3b8' }} minTickGap={16} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: '#94a3b8' }} />
              <Tooltip content={<ChartTooltip />} cursor={{ fill: '#f1f5f9', radius: 6 }} />
              <Bar dataKey="sent" stackId="a" fill={SERIES[0].color} stroke="#fff" strokeWidth={2} maxBarSize={28} />
              <Bar dataKey="failed" stackId="a" fill={SERIES[1].color} stroke="#fff" strokeWidth={2} radius={[4, 4, 0, 0]} maxBarSize={28} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}
