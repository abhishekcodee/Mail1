import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { CheckCircle2, ExternalLink, KeyRound, Plug, Save, Send, ShieldCheck } from 'lucide-react'
import { api } from '../services/api'
import { fmtDate } from '../services/format'
import { Button, Card, CardHeader, ErrorState, Field, PageHeader, PageLoader, Select } from '../components/ui'

const GMAIL = { host: 'smtp.gmail.com', port: 587, security: 'starttls' }

export default function SmtpSettings() {
  const [form, setForm] = useState(null)
  const [meta, setMeta] = useState(null)
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [sending, setSending] = useState(false)
  const [testTo, setTestTo] = useState('')

  const load = async () => {
    try {
      const s = await api.smtp()
      setMeta(s)
      setForm({ host: s.host || GMAIL.host, port: s.port || 587, security: s.security || 'starttls', username: s.username || '',
        password: '', sender_name: s.sender_name || '', sender_email: s.sender_email || '', daily_limit: s.daily_limit ?? 450 })
      setTestTo((t) => t || s.sender_email || s.username || '')
    } catch (e) { setError(e) }
  }
  useEffect(() => { load() }, [])

  if (error) return <ErrorState error={error} onRetry={load} />
  if (!form) return <PageLoader />

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))
  const body = () => ({ ...form, port: Number(form.port), daily_limit: Number(form.daily_limit) })

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const s = await api.saveSmtp(body())
      setMeta(s)
      setForm((f) => ({ ...f, password: '' }))
      toast.success('SMTP settings saved securely.')
    } catch (err) { toast.error(err.message) } finally { setSaving(false) }
  }
  const test = async () => {
    setTesting(true)
    try { const r = await api.testSmtp(body()); toast.success(r.message) }
    catch (err) { toast.error(err.message, { duration: 10000 }) } finally { setTesting(false) }
  }
  const sendTest = async () => {
    setSending(true)
    try { const r = await api.sendTestEmail({ to: testTo }); toast.success(r.message); load() }
    catch (err) { toast.error(err.message, { duration: 10000 }) } finally { setSending(false) }
  }

  return (
    <>
      <PageHeader title="SMTP settings" description="The email account your campaigns are sent from." />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <form onSubmit={save} className="space-y-6">
          <Card>
            <CardHeader title="Server" description="Gmail: smtp.gmail.com · port 587 · STARTTLS"
              actions={<Button type="button" size="sm" variant="secondary" onClick={() => setForm((f) => ({ ...f, ...GMAIL }))}>Use Gmail defaults</Button>} />
            <div className="grid gap-5 p-5 sm:grid-cols-[1fr_140px_180px]">
              <Field label="SMTP host" required><input className="input" value={form.host} onChange={set('host')} required /></Field>
              <Field label="Port" required><input className="input" type="number" value={form.port} onChange={set('port')} required min="1" max="65535" /></Field>
              <Field label="Security">
                <Select value={form.security} onChange={set('security')}>
                  <option value="starttls">STARTTLS (587)</option><option value="ssl">SSL/TLS (465)</option><option value="none">None (not recommended)</option>
                </Select>
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Authentication" description="Your password is encrypted on the server and never sent back to the browser." />
            <div className="grid gap-5 p-5 sm:grid-cols-2">
              <Field label="SMTP username" hint="Your full Gmail address."><input className="input" value={form.username} onChange={set('username')} autoComplete="off" placeholder="you@gmail.com" /></Field>
              <Field label="App password" hint={meta?.has_password ? 'A password is saved. Leave blank to keep it.' : 'The 16-character Google App Password.'}>
                <input className="input font-mono" type="password" value={form.password} onChange={set('password')} autoComplete="new-password"
                  placeholder={meta?.has_password ? '•••• •••• •••• ••••' : 'abcd efgh ijkl mnop'} />
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Sender defaults" />
            <div className="grid gap-5 p-5 sm:grid-cols-3">
              <Field label="Sender name"><input className="input" value={form.sender_name} onChange={set('sender_name')} placeholder="Your Company" /></Field>
              <Field label="Sender email"><input className="input" type="email" value={form.sender_email} onChange={set('sender_email')} placeholder="you@gmail.com" /></Field>
              <Field label="Daily sending limit" hint="0 = no limit. Gmail: ~500/day.">
                <input className="input" type="number" min="0" value={form.daily_limit} onChange={set('daily_limit')} />
              </Field>
            </div>
          </Card>

          <div className="flex flex-wrap gap-2">
            <Button type="submit" icon={Save} loading={saving}>Save settings</Button>
            <Button type="button" variant="secondary" icon={Plug} loading={testing} onClick={test}>Test connection</Button>
          </div>
        </form>

        <div className="space-y-6">
          <Card className="p-5">
            <div className="flex items-center gap-3">
              <span className={`grid size-10 place-items-center rounded-xl ${meta?.verified_at ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-500'}`}>
                {meta?.verified_at ? <CheckCircle2 className="size-5" /> : <Plug className="size-5" />}
              </span>
              <div>
                <div className="text-sm font-bold text-slate-900">{meta?.verified_at ? 'Connection verified' : meta?.has_password ? 'Not verified yet' : 'Not configured'}</div>
                <div className="text-xs text-slate-500">{meta?.verified_at ? `Last verified ${fmtDate(meta.verified_at)}` : meta?.source === 'environment' ? 'Using server environment defaults' : 'Save and send a test email'}</div>
              </div>
            </div>
            <div className="mt-5 border-t border-slate-100 pt-5">
              <label className="label">Send a test email</label>
              <div className="flex gap-2">
                <input className="input" type="email" value={testTo} onChange={(e) => setTestTo(e.target.value)} placeholder="you@gmail.com" />
                <Button variant="secondary" icon={Send} loading={sending} onClick={sendTest} disabled={!testTo}>Send</Button>
              </div>
              <p className="hint">Uses the saved settings.</p>
            </div>
          </Card>

          <Card className="p-5">
            <div className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900"><KeyRound className="size-4 text-brand-600" /> Create a Gmail App Password</div>
            <ol className="list-decimal space-y-2 pl-5 text-[13px] leading-relaxed text-slate-600">
              <li>Turn on <b>2-Step Verification</b> for your Google account.</li>
              <li>Open <a className="font-semibold text-brand-600 hover:underline" href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">myaccount.google.com/apppasswords <ExternalLink className="inline size-3" /></a>.</li>
              <li>Create an app password named “Sendwise” and copy the 16 characters.</li>
              <li>Paste it above with your Gmail address as the username, save, then send a test email.</li>
            </ol>
            <div className="mt-4 flex items-start gap-2 rounded-xl bg-slate-50 p-3 text-xs text-slate-500">
              <ShieldCheck className="mt-0.5 size-4 shrink-0 text-emerald-600" />
              Never use your normal Google password. App passwords can be revoked at any time from your Google account.
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}
