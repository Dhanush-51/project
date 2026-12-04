import { useStore } from '../../store/useStore'

export function ReviewQueue() {
  const snap = useStore((s) => s.snap)
  const review = useStore((s) => s.review)
  if (!snap) return null
  const items = snap.memories.filter((m) => snap.review.includes(m.id))
  if (!items.length) {
    return (
      <div className="empty">
        No dependent facts need review. When a premise changes (e.g. a server migrates), facts that depended on it appear here.
      </div>
    )
  }
  return (
    <div style={{ flex: 1, overflow: 'auto' }}>
      {items.map((m) => (
        <div className="fact review-item" key={m.id}>
          <b>{m.display_subject} · {m.pretty_attribute} = {m.value}</b>
          <div className="warn">⚠ {m.review?.reason} (premise {m.review?.premise})</div>
          <div className="muted">confidence is ×0.7 until re-confirmed</div>
          <div style={{ marginTop: 6 }}>
            <button className="small primary" onClick={() => void review(m.id, true)}>Still true — confirm</button>{' '}
            <button className="small" onClick={() => void review(m.id, false)}>No longer true — invalidate</button>
          </div>
        </div>
      ))}
    </div>
  )
}
