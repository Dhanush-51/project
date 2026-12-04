import type { Decision } from '../../api/types'
import { day } from '../../lib/format'
import { Badge } from './Badge'
import { ScoreGauge } from './ScoreGauge'

/** One engine decision with its reasons and (when it was a conflict) the score gauge. */
export function DecisionItem({ d, showMeta = true }: { d: Decision; showMeta?: boolean }) {
  return (
    <div className="log">
      <Badge kind={d.action} /> <span className="t">{d.text}</span>
      {showMeta && (
        <div className="meta">
          {d.source} · {day(d.at)}
          {d.memory_id ? ` · ${d.memory_id}` : ''}
        </div>
      )}
      <ul>
        {d.reasons.map((r, i) => (
          <li key={i}>{r}</li>
        ))}
      </ul>
      <ScoreGauge scores={d.scores} />
    </div>
  )
}
