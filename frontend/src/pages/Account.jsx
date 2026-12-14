import { useState } from 'react'
import { toast } from 'sonner'
import { KeyRound } from 'lucide-react'
import { api } from '../services/api'
import { useAuth } from '../hooks/useAuth'
import { useAsync } from '../hooks/useAsync'
import { fmtDate } from '../services/format'
import { Button, Card, CardHeader, Field, PageHeader } from '../components/ui'

export default function Account() {
  const { user } = useAuth()
  const { data: info } = useAsync(() => api.systemInfo(), [])
  const [f, setF] = useState({ current: '', next: '', confirm: '' })
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }))
  const submit = async (e) => {
    e.preventDefault()
    if (f.next.length < 10) return toast.error('New password must be at least 10 characters.')
    if (f.next !== f.confirm) return toast.error('The new passwords do not match.')
    setBusy(true)
    try { await api.changePassword(f.current, f.next); toast.success('Password changed.'); setF({ current: '', next: '', confirm: '' }) }
    catch (err) { toast.error(err.message) } finally { setBusy(false) }
  }
  return (
    <>
      <PageHeader title="Account" description="Your administrator profile and system status." />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Profile" />
          <dl className="divide-y divide-slate-100 text-sm">
            {[['Name', user?.name], ['Email', user?.email], ['Role', 'Administrator'], ['Member since', fmtDate(user?.created_at, { time: false })]].map(([k, v]) => (
              <div key={k} className="flex justify-between px-5 py-3"><dt className="text-slate-500">{k}</dt><dd className="font-medium text-slate-800">{v}</dd></div>
            ))}
          </dl>
          <CardHeader title="System" className="border-t" />
          <dl className="divide-y divide-slate-100 text-sm">
            {[['Environment', info?.environment], ['Database', info?.database], ['Background sender', info ? (info.worker_running ? 'Running' : 'Not running (cron mode)') : '…'],
              ['Max upload size', info ? `${info.max_upload_mb} MB` : '…'], ['Max recipients per import', info?.max_recipients_per_upload?.toLocaleString()]].map(([k, v]) => (
              <div key={k} className="flex justify-between px-5 py-3"><dt className="text-slate-500">{k}</dt><dd className="font-medium capitalize text-slate-800">{v ?? '…'}</dd></div>
            ))}
          </dl>
        </Card>
        <Card>
          <CardHeader title="Change password" description="At least 10 characters." />
          <form onSubmit={submit} className="space-y-4 p-5">
            <Field label="Current password"><input className="input" type="password" autoComplete="current-password" value={f.current} onChange={set('current')} required /></Field>
            <Field label="New password"><input className="input" type="password" autoComplete="new-password" value={f.next} onChange={set('next')} required minLength={10} /></Field>
            <Field label="Confirm new password"><input className="input" type="password" autoComplete="new-password" value={f.confirm} onChange={set('confirm')} required /></Field>
            <Button type="submit" icon={KeyRound} loading={busy}>Update password</Button>
          </form>
        </Card>
      </div>
    </>
  )
}
