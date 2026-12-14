import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '../services/api'
import { Button, ConfirmDialog, Field, Modal } from '../components/ui'

/** Start / schedule / pause / resume / stop / duplicate / delete / retry with confirmations. */
export function useCampaignActions(onChange) {
  const navigate = useNavigate()
  const [confirm, setConfirm] = useState(null)
  const [startFor, setStartFor] = useState(null)
  const [busy, setBusy] = useState(null)

  const run = async (campaign, action, body, successMsg) => {
    setBusy(`${campaign.id}:${action}`)
    try {
      const res = await api.campaignAction(campaign.id, action, body)
      toast.success(successMsg)
      onChange?.(res)
      return res
    } catch (e) {
      toast.error(e.message)
      throw e
    } finally {
      setBusy(null)
    }
  }

  const actions = {
    start: (c) => setStartFor(c),
    pause: (c) => run(c, 'pause', {}, 'Campaign paused. Sending stops after the current email.'),
    resume: (c) => run(c, 'resume', {}, 'Campaign resumed.'),
    stop: (c) => setConfirm({
      title: 'Stop this campaign?', confirmLabel: 'Stop campaign',
      description: `"${c.name}" will be cancelled. Recipients who have not been emailed yet will not receive it. This cannot be undone — duplicate the campaign to send again.`,
      onConfirm: () => run(c, 'stop', {}, 'Campaign stopped.'),
    }),
    retry: (c) => run(c, 'retry-failed', {}, 'Failed emails were queued again.'),
    duplicate: async (c) => {
      const res = await run(c, 'duplicate', {}, 'Campaign duplicated as a new draft.')
      navigate(`/campaigns/${res.id}`)
    },
    remove: (c, after) => setConfirm({
      title: 'Delete campaign?', confirmLabel: 'Delete',
      description: `"${c.name}" and its recipient list will be permanently deleted. Sent-email logs are kept for your records.`,
      onConfirm: async () => {
        try { await api.deleteCampaign(c.id); toast.success('Campaign deleted.'); if (after) after(); else onChange?.() }
        catch (e) { toast.error(e.message); throw e }
      },
    }),
  }

  const dialogs = (
    <>
      <ConfirmDialog open={!!confirm} onClose={() => setConfirm(null)} {...(confirm || {})} />
      <StartDialog campaign={startFor} onClose={() => setStartFor(null)}
        onStart={(body, msg) => run(startFor, 'start', body, msg)} />
    </>
  )
  return { actions, dialogs, busy }
}

function StartDialog({ campaign, onClose, onStart }) {
  const [mode, setMode] = useState('now')
  const [when, setWhen] = useState('')
  const [busy, setBusy] = useState(false)
  if (!campaign) return null
  const pending = campaign.stats?.pending ?? 0
  const submit = async () => {
    setBusy(true)
    try {
      if (mode === 'later') {
        if (!when) { toast.error('Pick a date and time.'); return }
        await onStart({ scheduled_at: new Date(when).toISOString() }, 'Campaign scheduled.')
      } else {
        await onStart({}, 'Campaign started. Emails are being sent in the background.')
      }
      onClose()
    } catch { /* toast shown */ } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title="Start campaign" description={`"${campaign.name}"`} size="sm"
      footer={<>
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button onClick={submit} loading={busy}>{mode === 'later' ? 'Schedule' : `Send to ${pending.toLocaleString()} recipients`}</Button>
      </>}>
      <div className="space-y-3">
        {[['now', 'Send now', 'Start sending immediately in the background.'], ['later', 'Schedule', 'Send automatically at a later date and time.']].map(([v, t, d]) => (
          <label key={v} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3.5 transition ${mode === v ? 'border-brand-400 bg-brand-50/50 ring-4 ring-brand-50' : 'border-slate-200 hover:border-slate-300'}`}>
            <input type="radio" name="mode" className="mt-1 accent-brand-600" checked={mode === v} onChange={() => setMode(v)} />
            <span><span className="block text-sm font-bold text-slate-900">{t}</span><span className="text-[13px] text-slate-500">{d}</span></span>
          </label>
        ))}
        {mode === 'later' && (
          <Field label="Send at (your local time)">
            <input type="datetime-local" className="input" value={when} onChange={(e) => setWhen(e.target.value)} />
          </Field>
        )}
        <p className="rounded-xl bg-slate-50 px-3.5 py-3 text-xs leading-relaxed text-slate-500">
          Each recipient gets their own individual email. Only send to people who have agreed to receive messages from you.
          You can pause or stop the campaign at any time.
        </p>
      </div>
    </Modal>
  )
}
