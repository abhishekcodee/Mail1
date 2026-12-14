import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { ArrowLeft, Eye, Info, Lock, Save, Send } from 'lucide-react'
import { api } from '../services/api'
import { Button, Card, CardHeader, ErrorState, Field, Modal, PageHeader, PageLoader } from '../components/ui'
import RichTextEditor from '../components/RichTextEditor'
import EmailPreview from '../components/EmailPreview'

const EMPTY = {
  name: '', sender_name: '', sender_email: '', reply_to: '', subject: '', body_html: '',
  settings: { send_delay_seconds: 3, max_retries: 3, retry_backoff_seconds: 60 },
}

export default function CampaignEditor() {
  const { id } = useParams()
  const isNew = !id
  const navigate = useNavigate()
  const [form, setForm] = useState(EMPTY)
  const [status, setStatus] = useState('draft')
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(null)
  const [saving, setSaving] = useState(false)
  const [errors, setErrors] = useState({})
  const [previewOpen, setPreviewOpen] = useState(false)
  const [testTo, setTestTo] = useState('')
  const [testing, setTesting] = useState(false)

  useEffect(() => {
    let alive = true
    const load = async () => {
      try {
        if (isNew) {
          const smtp = await api.smtp().catch(() => null)
          if (alive && smtp) setForm((f) => ({ ...f, sender_name: smtp.sender_name || '', sender_email: smtp.sender_email || '' }))
          if (alive && smtp?.sender_email) setTestTo(smtp.sender_email)
        } else {
          const c = await api.campaign(id)
          if (!alive) return
          setStatus(c.status)
          setForm({
            name: c.name, sender_name: c.sender_name, sender_email: c.sender_email, reply_to: c.reply_to,
            subject: c.subject, body_html: c.body_html, settings: c.settings || EMPTY.settings,
          })
          setTestTo(c.sender_email || '')
        }
      } catch (e) { if (alive) setLoadError(e) } finally { if (alive) setLoading(false) }
    }
    load()
    return () => { alive = false }
  }, [id, isNew])

  const contentLocked = !['draft', 'scheduled'].includes(status)
  const settingsLocked = status === 'running'
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e?.target ? e.target.value : e }))
  const setS = (k) => (e) => setForm((f) => ({ ...f, settings: { ...f.settings, [k]: e.target.value } }))

  const validate = () => {
    const err = {}
    if (!form.name.trim()) err.name = 'Give your campaign a name.'
    const emailRe = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
    if (form.sender_email && !emailRe.test(form.sender_email)) err.sender_email = 'Enter a valid email address.'
    if (form.reply_to && !emailRe.test(form.reply_to)) err.reply_to = 'Enter a valid email address.'
    if (/[\r\n]/.test(form.subject)) err.subject = 'Subject cannot contain line breaks.'
    setErrors(err)
    return Object.keys(err).length === 0
  }

  const payload = () => {
    const settings = {
      send_delay_seconds: Number(form.settings.send_delay_seconds),
      max_retries: Number(form.settings.max_retries),
      retry_backoff_seconds: Number(form.settings.retry_backoff_seconds),
    }
    if (contentLocked) return settingsLocked ? { name: form.name } : { name: form.name, settings }
    return { ...form, settings }
  }

  const save = async (e) => {
    e?.preventDefault()
    if (!validate()) return
    setSaving(true)
    try {
      if (isNew) {
        const c = await api.createCampaign(payload())
        toast.success('Campaign created. Now add your recipients.')
        navigate(`/campaigns/${c.id}?tab=recipients`)
      } else {
        await api.updateCampaign(id, payload())
        toast.success('Campaign saved.')
        navigate(`/campaigns/${id}`)
      }
    } catch (err) {
      toast.error(err.message)
    } finally {
      setSaving(false)
    }
  }

  const sendTest = async () => {
    if (!testTo) return toast.error('Enter an email address for the test.')
    setTesting(true)
    try {
      const r = await api.sendTestEmail({
        to: testTo, subject: form.subject, body_html: form.body_html, sender_name: form.sender_name,
        sender_email: form.sender_email, reply_to: form.reply_to, campaign_id: isNew ? undefined : Number(id),
      })
      toast.success(r.message)
    } catch (err) {
      toast.error(err.message)
    } finally {
      setTesting(false)
    }
  }

  if (loading) return <PageLoader />
  if (loadError) return <ErrorState error={loadError} />

  return (
    <form onSubmit={save}>
      <PageHeader
        back={<Link to={isNew ? '/campaigns' : `/campaigns/${id}`} className="mb-2 inline-flex items-center gap-1.5 text-[13px] font-semibold text-slate-500 hover:text-slate-800"><ArrowLeft className="size-4" /> Back</Link>}
        title={isNew ? 'New campaign' : 'Edit campaign'}
        description="Write one message — it is delivered to every recipient as an individual email."
        actions={<>
          <Button type="button" variant="secondary" icon={Eye} onClick={() => setPreviewOpen(true)} className="xl:hidden">Preview</Button>
          <Button type="submit" icon={Save} loading={saving}>{isNew ? 'Save & add recipients' : 'Save changes'}</Button>
        </>} />

      {contentLocked && (
        <div className="mb-6 flex items-start gap-3 rounded-2xl border border-sky-200 bg-sky-50 px-5 py-4 text-[13px] text-sky-900">
          <Lock className="mt-0.5 size-4 shrink-0" />
          <span>This campaign has already started sending, so its content is locked — every recipient must receive the identical email.
            {settingsLocked ? ' Pause it to change sending settings.' : ' You can still rename it and change sending settings.'} Duplicate the campaign to send a new version.</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_440px]">
        <div className="space-y-6">
          <Card>
            <CardHeader title="Campaign details" />
            <div className="grid gap-5 p-5 sm:grid-cols-2">
              <Field label="Campaign name" required error={errors.name} className="sm:col-span-2" hint="Internal name, recipients never see it.">
                <input className="input" value={form.name} onChange={set('name')} placeholder="e.g. December product update" maxLength={200} />
              </Field>
              <Field label="Sender name" hint="Shown as the 'From' name.">
                <input className="input" value={form.sender_name} onChange={set('sender_name')} disabled={contentLocked} placeholder="Your Company" maxLength={120} />
              </Field>
              <Field label="Sender email" error={errors.sender_email} hint="Gmail only allows your own address or a verified alias.">
                <input className="input" type="email" value={form.sender_email} onChange={set('sender_email')} disabled={contentLocked} placeholder="you@gmail.com" />
              </Field>
              <Field label="Reply-to (optional)" error={errors.reply_to} className="sm:col-span-2">
                <input className="input" type="email" value={form.reply_to} onChange={set('reply_to')} disabled={contentLocked} placeholder="replies@company.com" />
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Email content" description="Identical subject and body for every recipient." />
            <div className="space-y-5 p-5">
              <Field label="Subject" error={errors.subject}>
                <input className="input text-[15px] font-semibold" value={form.subject} onChange={set('subject')} disabled={contentLocked} placeholder="What's this email about?" maxLength={500} />
              </Field>
              <Field label="Message">
                <RichTextEditor value={form.body_html} onChange={set('body_html')} disabled={contentLocked} />
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="Sending settings" description="Slow, steady sending protects your account's reputation." />
            <div className="grid gap-5 p-5 sm:grid-cols-3">
              <Field label="Delay between emails (s)" hint="3–10 s recommended for Gmail.">
                <input className="input" type="number" min="0" max="600" step="0.5" value={form.settings.send_delay_seconds} onChange={setS('send_delay_seconds')} disabled={settingsLocked} />
              </Field>
              <Field label="Retries on temporary errors" hint="Permanent errors are not retried.">
                <input className="input" type="number" min="0" max="10" value={form.settings.max_retries} onChange={setS('max_retries')} disabled={settingsLocked} />
              </Field>
              <Field label="First retry after (s)" hint="Doubles on every further retry.">
                <input className="input" type="number" min="5" max="3600" value={form.settings.retry_backoff_seconds} onChange={setS('retry_backoff_seconds')} disabled={settingsLocked} />
              </Field>
            </div>
          </Card>
        </div>

        <div className="space-y-6 xl:sticky xl:top-8 xl:self-start">
          <div className="hidden xl:block">
            <div className="mb-2 text-[13px] font-bold text-slate-700">Live preview</div>
            <EmailPreview senderName={form.sender_name} senderEmail={form.sender_email} subject={form.subject} html={form.body_html} />
          </div>
          <Card>
            <CardHeader title="Send a test email" description="Check how it looks in a real inbox first." />
            <div className="p-5">
              <div className="flex gap-2">
                <input className="input" type="email" value={testTo} onChange={(e) => setTestTo(e.target.value)} placeholder="you@gmail.com" />
                <Button type="button" variant="secondary" icon={Send} loading={testing} onClick={sendTest}>Send</Button>
              </div>
              <p className="hint flex items-start gap-1.5"><Info className="mt-px size-3.5 shrink-0" /> Uses your saved SMTP settings. The subject is prefixed with [TEST].</p>
            </div>
          </Card>
        </div>
      </div>

      <Modal open={previewOpen} onClose={() => setPreviewOpen(false)} title="Email preview" size="lg">
        <EmailPreview senderName={form.sender_name} senderEmail={form.sender_email} subject={form.subject} html={form.body_html} />
      </Modal>
    </form>
  )
}
