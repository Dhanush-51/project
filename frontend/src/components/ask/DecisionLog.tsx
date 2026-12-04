import { useStore } from '../../store/useStore'
import { DecisionItem } from '../common/DecisionItem'

export function DecisionLog() {
  const decisions = useStore((s) => s.snap?.decisions)
  const items = decisions ? [...decisions].reverse().slice(0, 80) : []
  return (
    <section className="card grow-card" aria-labelledby="log-h">
      <h2 id="log-h" className="card-title">Decision log <small className="muted">— why every memory changed</small></h2>
      <div className="scroll-body">
        {items.length === 0
          ? <div className="empty">Nothing yet — add a statement or press “Next demo step”.</div>
          : items.map((d) => <DecisionItem key={d.id} d={d} />)}
      </div>
    </section>
  )
}
