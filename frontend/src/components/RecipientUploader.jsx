import { useMemo, useRef, useState } from 'react'
import clsx from 'clsx'
import { toast } from 'sonner'
import { AlertCircle, CheckCircle2, ClipboardPaste, Copy, FileSpreadsheet, Search, UploadCloud, X } from 'lucide-react'
import { api } from '../services/api'
import { Button, Field, Modal, Select } from './ui'

const ACCEPT = '.csv,.xlsx,.xls'
const PAGE = 50

/** Upload CSV/XLSX/XLS → server parses & validates → preview, remove rows → import. */
export default function RecipientUploader({ campaignId, disabled, onImported }) {
  const inputRef = useRef(null)
  const [drag, setDrag] = useState(false)
  const [parsing, setParsing] = useState(false)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [pasteOpen, setPasteOpen] = useState(false)

  const parse = async (f, column) => {
    if (!f) return
    const ext = f.name.split('.').pop().toLowerCase()
    if (!['csv', 'xlsx', 'xls'].includes(ext)) return toast.error('Upload a .csv, .xlsx or .xls file.')
    setParsing(true)
    try {
      const res = await api.parseFile(f, column)
      setFile(f)
      setPreview(res)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setParsing(false)
      if (inputRef.current) inputRef.current.value = ''
    }
  }

  return (
    <>
      <div
        onDragOver={(e) => { e.preventDefault(); if (!disabled) setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); if (!disabled) parse(e.dataTransfer.files?.[0]) }}
        className={clsx('relative flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition',
          drag ? 'border-brand-400 bg-brand-50/60' : 'border-slate-200 bg-slate-50/50', disabled && 'opacity-60')}>
        <div className="mb-3 grid size-12 place-items-center rounded-2xl bg-white text-brand-600 shadow-card ring-1 ring-slate-200">
          <UploadCloud className="size-6" />
        </div>
        <p className="text-[15px] font-bold text-slate-900">Drop your Excel or CSV file here</p>
        <p className="mt-1 text-[13px] text-slate-500">.xlsx, .xls or .csv · the email column is detected automatically</p>
        <div className="mt-5 flex flex-wrap justify-center gap-2">
          <Button type="button" icon={FileSpreadsheet} loading={parsing} disabled={disabled} onClick={() => inputRef.current?.click()}>Choose file</Button>
          <Button type="button" variant="secondary" icon={ClipboardPaste} disabled={disabled} onClick={() => setPasteOpen(true)}>Paste emails</Button>
        </div>
        <input ref={inputRef} type="file" accept={ACCEPT} hidden onChange={(e) => parse(e.target.files?.[0])} />
      </div>

      {preview && (
        <PreviewModal preview={preview} file={file} campaignId={campaignId}
          onColumn={(col) => parse(file, col)} reparsing={parsing}
          onClose={() => setPreview(null)} onImported={(r) => { setPreview(null); onImported?.(r) }} />
      )}
      {pasteOpen && <PasteModal campaignId={campaignId} onClose={() => setPasteOpen(false)} onImported={(r) => { setPasteOpen(false); onImported?.(r) }} />}
    </>
  )
}

function Summary({ label, value, tone, icon: Icon }) {
  const tones = { emerald: 'text-emerald-700 bg-emerald-50 ring-emerald-100', rose: 'text-rose-700 bg-rose-50 ring-rose-100', amber: 'text-amber-700 bg-amber-50 ring-amber-100' }
  return (
    <div className={clsx('flex items-center gap-3 rounded-xl px-4 py-3 ring-1', tones[tone])}>
      <Icon className="size-5" />
      <div><div className="text-xl leading-none font-extrabold tabular-nums">{value.toLocaleString()}</div><div className="mt-0.5 text-xs font-semibold">{label}</div></div>
    </div>
  )
}

function PreviewModal({ preview, file, campaignId, onColumn, reparsing, onClose, onImported }) {
  const [removed, setRemoved] = useState(() => new Set())
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [tab, setTab] = useState('valid')
  const [importing, setImporting] = useState(false)

  const kept = useMemo(() => preview.valid.filter((r) => !removed.has(r.email)), [preview, removed])
  const visible = useMemo(() => {
    const s = q.trim().toLowerCase()
    return s ? kept.filter((r) => r.email.includes(s) || r.name.toLowerCase().includes(s)) : kept
  }, [kept, q])
  const pages = Math.max(1, Math.ceil(visible.length / PAGE))

  const doImport = async () => {
    if (!kept.length) return toast.error('There are no valid recipients to import.')
    setImporting(true)
    try {
      const r = await api.addRecipients(campaignId, kept)
      toast.success(`${r.added.toLocaleString()} recipients imported${r.duplicates ? ` · ${r.duplicates} already in this campaign` : ''}.`)
      onImported(r)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setImporting(false)
    }
  }

  return (
    <Modal open onClose={onClose} size="xl" title="Review recipients" description={file?.name}
      footer={<>
        <span className="mr-auto self-center text-[13px] text-slate-500">{kept.length.toLocaleString()} recipients will be imported</span>
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button onClick={doImport} loading={importing} disabled={!kept.length}>Import {kept.length.toLocaleString()} recipients</Button>
      </>}>
      <div className="grid gap-3 sm:grid-cols-3">
        <Summary label="Valid & unique" value={kept.length} tone="emerald" icon={CheckCircle2} />
        <Summary label="Invalid" value={preview.invalid.length} tone="rose" icon={AlertCircle} />
        <Summary label="Duplicates removed" value={preview.duplicates.length} tone="amber" icon={Copy} />
      </div>

      <div className="mt-5 flex flex-wrap items-end gap-3">
        <Field label="Email column" className="w-full sm:w-64">
          <Select value={preview.email_column} disabled={reparsing} onChange={(e) => onColumn(Number(e.target.value))}>
            {preview.columns.map((c, i) => <option key={i} value={i}>{c}</option>)}
          </Select>
        </Field>
        <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
          {[['valid', `Valid (${kept.length})`], ['invalid', `Invalid (${preview.invalid.length})`], ['duplicates', `Duplicates (${preview.duplicates.length})`]].map(([v, l]) => (
            <button key={v} onClick={() => setTab(v)} className={clsx('rounded-lg px-3 py-1.5 text-[13px] font-semibold', tab === v ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500')}>{l}</button>
          ))}
        </div>
        {tab === 'valid' && (
          <div className="relative ml-auto w-full sm:w-60">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-slate-400" />
            <input className="input pl-9" placeholder="Filter…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
          </div>
        )}
      </div>

      <div className="mt-4 max-h-[42vh] overflow-auto rounded-xl border border-slate-200">
        <table className="w-full">
          {tab === 'valid' && (<>
            <thead className="table-head sticky top-0 bg-slate-50"><tr><th>#</th><th>Email</th><th>Name</th><th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {visible.slice((page - 1) * PAGE, page * PAGE).map((r, i) => (
                <tr key={r.email} className="table-row !py-2">
                  <td className="w-12 text-xs text-slate-400">{(page - 1) * PAGE + i + 1}</td>
                  <td className="font-medium text-slate-900">{r.email}</td>
                  <td className="text-slate-500">{r.name || '—'}</td>
                  <td className="w-10 text-right">
                    <button onClick={() => setRemoved((s) => new Set(s).add(r.email))} title="Remove" className="rounded-lg p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"><X className="size-4" /></button>
                  </td>
                </tr>
              ))}
              {!visible.length && <tr><td colSpan={4} className="px-4 py-8 text-center text-sm text-slate-500">No recipients.</td></tr>}
            </tbody>
          </>)}
          {tab === 'invalid' && (<>
            <thead className="table-head sticky top-0 bg-slate-50"><tr><th>Row</th><th>Value</th><th>Reason</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {preview.invalid.map((r) => (
                <tr key={r.row} className="table-row"><td className="w-16 text-slate-400">{r.row}</td><td className="font-medium text-rose-700">{r.value}</td><td className="text-slate-500">{r.reason}</td></tr>
              ))}
              {!preview.invalid.length && <tr><td colSpan={3} className="px-4 py-8 text-center text-sm text-slate-500">No invalid addresses found. 🎉</td></tr>}
            </tbody>
          </>)}
          {tab === 'duplicates' && (<>
            <thead className="table-head sticky top-0 bg-slate-50"><tr><th>Row</th><th>Email (already in the list)</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {preview.duplicates.map((r) => (<tr key={r.row} className="table-row"><td className="w-16 text-slate-400">{r.row}</td><td>{r.email}</td></tr>))}
              {!preview.duplicates.length && <tr><td colSpan={2} className="px-4 py-8 text-center text-sm text-slate-500">No duplicates.</td></tr>}
            </tbody>
          </>)}
        </table>
      </div>
      {tab === 'valid' && pages > 1 && (
        <div className="mt-3 flex items-center justify-end gap-2 text-[13px] text-slate-500">
          <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>Prev</Button>
          {page} / {pages}
          <Button size="sm" variant="ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}
      {removed.size > 0 && (
        <p className="mt-3 text-[13px] text-slate-500">{removed.size} removed · <button className="font-semibold text-brand-600" onClick={() => setRemoved(new Set())}>Undo all</button></p>
      )}
    </Modal>
  )
}

function PasteModal({ campaignId, onClose, onImported }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const emails = useMemo(() => text.split(/[\s,;]+/).map((s) => s.trim()).filter(Boolean), [text])
  const submit = async () => {
    if (!emails.length) return
    setBusy(true)
    try {
      const r = await api.addRecipients(campaignId, emails.map((email) => ({ email })))
      toast.success(`${r.added} added · ${r.duplicates} duplicates · ${r.invalid.length} invalid`)
      onImported(r)
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title="Paste email addresses" description="Separate addresses with new lines, commas or spaces."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy} disabled={!emails.length}>Add {emails.length || ''} addresses</Button></>}>
      <textarea className="input min-h-56 font-mono text-[13px]" value={text} onChange={(e) => setText(e.target.value)} placeholder={'user1@gmail.com\nuser2@gmail.com'} autoFocus />
      <p className="hint">Invalid addresses and duplicates are skipped automatically.</p>
    </Modal>
  )
}
