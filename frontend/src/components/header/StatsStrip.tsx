import { actionColor } from '../../lib/colors'
import { useStore } from '../../store/useStore'
import { Badge } from '../common/Badge'

const HANDLED = ['REPLACE', 'REJECT', 'DISPUTE', 'RESOLVE', 'RETRACT', 'MODIFY']

export function StatsStrip() {
  const snap = useStore((s) => s.snap)
  if (!snap) return <div className="stats" />
  const counts = snap.decision_counts ?? {}
  const total = snap.n_decisions || 1
  const keys = Object.keys(counts).sort((a, b) => counts[b] - counts[a])
  const handled = HANDLED.reduce((n, k) => n + (counts[k] ?? 0), 0)
  return (
    <div className="stats">
      <span><b>{snap.memories.length}</b> memories</span>
      <span><b>{snap.n_decisions}</b> decisions</span>
      <span>conflicts handled: <b>{handled}</b></span>
      {snap.review.length > 0 && <span className="warn">⚠ {snap.review.length} need review</span>}
      <div className="sbar" role="img" aria-label="mix of decisions">
        {keys.map((k) => (
          <i key={k} title={`${k} ${counts[k]}`} style={{ width: `${(counts[k] / total) * 100}%`, background: actionColor(k) }} />
        ))}
      </div>
      {keys.map((k) => (
        <Badge key={k} kind={k}>{k} {counts[k]}</Badge>
      ))}
    </div>
  )
}
