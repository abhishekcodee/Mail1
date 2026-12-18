import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { CheckCircle2, ExternalLink, KeyRound, Plug, Save, Send, ShieldCheck } from 'lucide-react'
import { api } from '../services/api'
import { fmtDate } from '../services/format'
import { Button, Card, CardHeader, ErrorState, Field, PageHeader, PageLoader, Select } from '../components/ui'

const GMAIL = { host: 'smtp.gmail.com', port: 587, security: 'starttls' }
const BREVO = 'brevo'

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
      const isBrevo = s.security === BREVO
      setForm({ method: isBrevo ? BREVO : 'smtp',
        host: isBrevo ? GMAIL.host : s.host || GMAIL.host, port: isBrevo ? 587 : s.port || 587,
        security: isBrevo ? 'starttls' : s.security || 'starttls', username: s.username || '',
        password: '', sender_name: s.sender_name || '', sender_email: s.sender_email || '', daily_limit: s.daily_limit ?? 450 })
      setTestTo((t) => t || s.sender_email || s.username || '')
    } catch (e) { setError(e) }
  }
  useEffect(() => { load() }, [])

  if (error) return <ErrorState error={error} onRetry={load} />
  if (!form) return <PageLoader />

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))
  const brevo = form.method === BREVO
  const savedBrevo = meta?.security === BREVO
  // the saved secret only counts for the method it was saved with
  const hasSecret = meta?.has_password && savedBrevo === brevo
  const body = () => {
    const { method, ...rest } = form
    const b = { ...rest, port: Number(form.port), daily_limit: Number(form.daily_limit) }
    return method === BREVO ? { ...b, security: BREVO, host: 'api.brevo.com', port: 443, username: '' } : b
  }
  const setMethod = (method) => setForm((f) => ({ ...f, method, password: '',
    daily_limit: method === BREVO && Number(f.daily_limit) === 450 ? 300 : method !== BREVO && Number(f.daily_limit) === 300 ? 450 : f.daily_limit }))

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const s = await api.saveSmtp(body())
      setMeta(s)
      setForm((f) => ({ ...f, password: '' }))
      toast.success('Sending settings saved securely.')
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
      <PageHeader title="SMTP settings" description="How and from which address your campaigns are sent." />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <form onSubmit={save} className="space-y-6">
          <Card>
            <CardHeader title="Sending method" description="Render's free plan blocks outgoing SMTP. Use Brevo there; it sends over HTTPS." />
            <div className="grid gap-3 p-5 sm:grid-cols-2">
              {[{ id: BREVO, title: 'Brevo (HTTPS API)', text: 'Works on Render free. 300 emails/day free.' },
                { id: 'smtp', title: 'SMTP (Gmail or other)', text: 'Needs a host that allows ports 587/465.' }].map((m) => (
                <button key={m.id} type="button" onClick={() => setMethod(m.id)} aria-pressed={form.method === m.id}
                  className={`rounded-xl border p-4 text-left transition ${form.method === m.id ? 'border-brand-500 bg-brand-50 ring-2 ring-brand-500/20' : 'border-slate-200 hover:border-slate-300'}`}>
                  <div className="text-sm font-bold text-slate-900">{m.title}</div>
                  <div className="mt-1 text-xs text-slate-500">{m.text}</div>
                </button>
              ))}
            </div>
          </Card>

          {brevo ? (
          <Card>
            <CardHeader title="Brevo API key" description="Encrypted on the server and never sent back to the browser." />
            <div className="p-5">
              <Field label="API key" required={!hasSecret} hint={hasSecret ? 'A key is saved. Leave blank to keep it.' : 'Brevo > SMTP & API > API keys > Generate a new API key.'}>
                <input className="input font-mono" type="password" value={form.password} onChange={set('password')} autoComplete="new-password"
                  placeholder={hasSecret ? '••••••••••••••••' : 'xkeysib-…'} required={!hasSecret} />
              </Field>
            </div>
          </Card>
          ) : (<>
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
              <Field label="App password" hint={hasSecret ? 'A password is saved. Leave blank to keep it.' : 'The 16-character Google App Password.'}>
                <input className="input font-mono" type="password" value={form.password} onChange={set('password')} autoComplete="new-password"
                  placeholder={hasSecret ? '•••• •••• •••• ••••' : 'abcd efgh ijkl mnop'} />
              </Field>
            </div>
          </Card>
          </>)}

          <Card>
            <CardHeader title="Sender defaults" />
            <div className="grid gap-5 p-5 sm:grid-cols-3">
              <Field label="Sender name"><input className="input" value={form.sender_name} onChange={set('sender_name')} placeholder="Your Company" /></Field>
              <Field label="Sender email" required={brevo} hint={brevo ? 'Must be a verified sender in Brevo.' : undefined}>
                <input className="input" type="email" value={form.sender_email} onChange={set('sender_email')} placeholder="you@gmail.com" required={brevo} />
              </Field>
              <Field label="Daily sending limit" hint={brevo ? '0 = no limit. Brevo free: 300/day.' : '0 = no limit. Gmail: ~500/day.'}>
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
                <div className="text-sm font-bold text-slate-900">{meta?.verified_at ? `Connection verified${savedBrevo ? ' · Brevo' : ''}` : meta?.has_password ? 'Not verified yet' : 'Not configured'}</div>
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

          {brevo ? (
          <Card className="p-5">
            <div className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900"><KeyRound className="size-4 text-brand-600" /> Set up Brevo (free)</div>
            <ol className="list-decimal space-y-2 pl-5 text-[13px] leading-relaxed text-slate-600">
              <li>Create a free account at <a className="font-semibold text-brand-600 hover:underline" href="https://www.brevo.com" target="_blank" rel="noreferrer">brevo.com <ExternalLink className="inline size-3" /></a>.</li>
              <li>Go to <b>Senders, domains &amp; dedicated IPs → Senders</b>, add your Gmail address and click the confirmation link Brevo emails you.</li>
              <li>Go to <b>SMTP &amp; API → API keys</b> and generate a key.</li>
              <li>If Brevo blocks unknown IPs, turn that off in <b>Security → Authorised IPs</b> (Render's IPs change).</li>
              <li>Paste the key above, enter the verified sender email, save, then send a test email.</li>
            </ol>
          </Card>
          ) : (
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
          )}
        </div>
      </div>
    </>
  )
}
