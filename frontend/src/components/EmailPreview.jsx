import { useMemo, useState } from 'react'
import clsx from 'clsx'
import { Monitor, Smartphone } from 'lucide-react'

const PREVIEW_CSS = `body{margin:0;font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.6;color:#1f2937;background:#fff}
.w{max-width:640px;margin:0 auto;padding:24px}p{margin:0 0 .85em}a{color:#4f46e5}ul,ol{padding-left:1.4em}
blockquote{border-left:3px solid #c7d2fe;margin:0 0 .85em;padding-left:1em;color:#475569}hr{border:0;border-top:1px solid #e2e8f0}img{max-width:100%}`

/** Inbox-style preview. The HTML is rendered in a sandboxed iframe (no scripts). */
export default function EmailPreview({ senderName, senderEmail, subject, html, recipient = 'recipient@example.com' }) {
  const [device, setDevice] = useState('desktop')
  const doc = useMemo(() => `<!doctype html><html><head><meta charset="utf-8"><style>${PREVIEW_CSS}</style></head><body><div class="w">${html || '<p style="color:#94a3b8">Your message will appear here.</p>'}</div></body></html>`, [html])
  const initials = (senderName || senderEmail || '?').slice(0, 1).toUpperCase()
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50 px-4 py-2">
        <div className="flex gap-1.5"><span className="size-2.5 rounded-full bg-rose-300" /><span className="size-2.5 rounded-full bg-amber-300" /><span className="size-2.5 rounded-full bg-emerald-300" /></div>
        <div className="flex rounded-lg bg-white p-0.5 ring-1 ring-slate-200">
          {[['desktop', Monitor], ['mobile', Smartphone]].map(([d, Icon]) => (
            <button key={d} type="button" onClick={() => setDevice(d)} aria-label={d}
              className={clsx('rounded-md p-1.5', device === d ? 'bg-slate-900 text-white' : 'text-slate-400 hover:text-slate-700')}>
              <Icon className="size-3.5" />
            </button>
          ))}
        </div>
      </div>
      <div className="border-b border-slate-100 px-5 py-4">
        <h3 className="mb-3 text-lg font-bold text-slate-900">{subject || <span className="text-slate-400">(no subject)</span>}</h3>
        <div className="flex items-center gap-3">
          <div className="grid size-9 place-items-center rounded-full bg-gradient-to-br from-brand-500 to-violet-500 text-sm font-bold text-white">{initials}</div>
          <div className="min-w-0 text-[13px]">
            <div className="truncate"><b className="text-slate-900">{senderName || senderEmail || 'Sender'}</b> <span className="text-slate-500">&lt;{senderEmail || 'sender@gmail.com'}&gt;</span></div>
            <div className="truncate text-slate-500">to {recipient}</div>
          </div>
        </div>
      </div>
      <div className={clsx('mx-auto bg-white transition-all', device === 'mobile' ? 'max-w-[375px] border-x border-slate-100' : 'w-full')}>
        <iframe title="Email preview" sandbox="" srcDoc={doc} className="h-[460px] w-full" />
      </div>
    </div>
  )
}
