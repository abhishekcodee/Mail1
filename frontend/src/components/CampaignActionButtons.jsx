import { Copy, Pause, Pencil, Play, RotateCcw, Square, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button } from './ui'

/** Primary lifecycle buttons for a campaign, depending on its status. */
export default function CampaignActionButtons({ campaign: c, actions, busy, compact = false, onDeleted }) {
  const b = (a) => busy === `${c.id}:${a}`
  const size = compact ? 'sm' : 'md'
  const canEdit = ['draft', 'scheduled', 'paused'].includes(c.status)
  return (
    <>
      {['draft', 'failed'].includes(c.status) && (
        <Button size={size} icon={Play} loading={b('start')} onClick={() => actions.start(c)}>{c.status === 'failed' ? 'Restart' : 'Start campaign'}</Button>
      )}
      {c.status === 'scheduled' && <Button size={size} icon={Play} onClick={() => actions.start(c)}>Send now</Button>}
      {['running', 'scheduled'].includes(c.status) && (
        <Button size={size} variant="secondary" icon={Pause} loading={b('pause')} onClick={() => actions.pause(c)}>Pause</Button>
      )}
      {c.status === 'paused' && <Button size={size} variant="success" icon={Play} loading={b('resume')} onClick={() => actions.resume(c)}>Resume</Button>}
      {['running', 'paused', 'scheduled'].includes(c.status) && (
        <Button size={size} variant="danger-ghost" icon={Square} onClick={() => actions.stop(c)}>Stop</Button>
      )}
      {['completed', 'failed', 'paused'].includes(c.status) && c.stats.failed > 0 && (
        <Button size={size} variant="secondary" icon={RotateCcw} loading={b('retry-failed')} onClick={() => actions.retry(c)}>Retry failed</Button>
      )}
      {canEdit && <Link to={`/campaigns/${c.id}/edit`}><Button size={size} variant="secondary" icon={Pencil}>Edit</Button></Link>}
      <Button size={size} variant="secondary" icon={Copy} loading={b('duplicate')} onClick={() => actions.duplicate(c)}>Duplicate</Button>
      {c.status !== 'running' && (
        <Button size={size} variant="danger-ghost" icon={Trash2} onClick={() => actions.remove(c, onDeleted)} aria-label="Delete">{compact ? '' : 'Delete'}</Button>
      )}
    </>
  )
}
