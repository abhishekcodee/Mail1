import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Download, RotateCcw, ScrollText, Search } from 'lucide-react'
import { api } from '../services/api'
import { useAsync, useDebounced } from '../hooks/useAsync'
import { Button, Card, EmptyState, ErrorState, PageHeader, Pagination, Select, Spinner } from '../components/ui'
import LogsTable from '../components/LogsTable'

const INITIAL = { search: '', status: '', campaign_id: '', date_from: '', date_to: '' }

export default function Logs() {
  const [f, setF] = useState(INITIAL)
  const [page, setPage] = useState(1)
  const [perPage, setPerPage] = useState(25)
  const search = useDebounced(f.search)
  const filters = { ...f, search }
  const key = JSON.stringify(filters)
  useEffect(() => setPage(1), [key, perPage])
  const { data, error, loading, reload } = useAsync(() => api.logs({ ...filters, page, per_page: perPage }), [key, page, perPage], { interval: 10000 })
  const { data: campaigns } = useAsync(() => api.campaigns({ per_page: 100 }), [])
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }))
  const exportAs = async (fmt) => {
    try { await api.exportLogs(filters, fmt); toast.success('Export downloaded.') } catch (e) { toast.error(e.message) }
  }
  const dirty = JSON.stringify(f) !== JSON.stringify(INITIAL)

  return (
    <>
      <PageHeader title="Email logs" description="Complete history of every send attempt. Times are shown in your local time zone."
        actions={<>
          <Button variant="secondary" icon={Download} onClick={() => exportAs('xlsx')}>Export Excel</Button>
          <Button variant="secondary" icon={Download} onClick={() => exportAs('csv')}>Export CSV</Button>
        </>} />

      <Card className="mb-5 p-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.6fr_1fr_1fr_0.9fr_0.9fr_auto]">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-10" placeholder="Search recipient, subject, error…" value={f.search} onChange={set('search')} />
          </div>
          <Select value={f.campaign_id} onChange={set('campaign_id')}>
            <option value="">All campaigns</option>
            {campaigns?.items.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
          <Select value={f.status} onChange={set('status')}>
            <option value="">All statuses</option><option value="sent">Sent</option><option value="failed">Failed</option>
            <option value="retrying">Retrying</option><option value="test">Test</option>
          </Select>
          <input type="date" className="input" value={f.date_from} onChange={set('date_from')} aria-label="From date" />
          <input type="date" className="input" value={f.date_to} onChange={set('date_to')} aria-label="To date" />
          <Button variant="ghost" icon={RotateCcw} disabled={!dirty} onClick={() => setF(INITIAL)}>Reset</Button>
        </div>
      </Card>

      <Card>
        {error && !data ? <div className="p-5"><ErrorState error={error} onRetry={reload} /></div>
          : loading && !data ? <div className="grid h-60 place-items-center"><Spinner /></div>
          : !data.items.length ? (
            <EmptyState icon={ScrollText} title={dirty ? 'No logs match your filters' : 'No emails sent yet'}
              description={dirty ? 'Adjust or reset the filters.' : 'Every email the system sends is recorded here.'} />
          ) : (<>
            <LogsTable items={data.items} />
            <div className="flex flex-wrap items-center justify-between border-t border-slate-100">
              <div className="flex items-center gap-2 px-4 py-3 text-[13px] text-slate-500">
                Rows
                <Select className="!h-8 !w-20 !py-1 !text-[13px]" value={perPage} onChange={(e) => setPerPage(Number(e.target.value))}>
                  {[25, 50, 100, 200].map((n) => <option key={n}>{n}</option>)}
                </Select>
              </div>
              <div className="flex-1 [&>div]:border-0"><Pagination page={page} perPage={data.per_page} total={data.total} onChange={setPage} /></div>
            </div>
          </>)}
      </Card>
    </>
  )
}
