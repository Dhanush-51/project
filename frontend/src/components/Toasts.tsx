import { actionColor } from '../lib/colors'
import { useStore } from '../store/useStore'
import { Badge } from './common/Badge'

export function Toasts() {
  const toasts = useStore((s) => s.toasts)
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast${t.leaving ? ' out' : ''}`} style={{ borderLeftColor: actionColor(t.action) }}>
          <Badge kind={t.action} /> <b>{t.text}</b>
          <div className="muted">{t.reason}</div>
        </div>
      ))}
    </div>
  )
}
