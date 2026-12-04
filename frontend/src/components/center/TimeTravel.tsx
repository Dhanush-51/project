import { isoDay } from '../../lib/format'
import { timeBounds } from '../../lib/visibility'
import { useStore } from '../../store/useStore'

/** Scrubs the whole graph back in world time. Right end = live. */
export function TimeTravel() {
  const snap = useStore((s) => s.snap)
  const at = useStore((s) => s.scrubAt)
  const setScrub = useStore((s) => s.setScrub)
  if (!snap) return null
  const [lo, hi] = timeBounds(snap.memories, snap.now)
  const value = at == null ? 1000 : Math.round(((at - lo) / (hi - lo || 1)) * 1000)
  return (
    <div className="row" style={{ marginTop: 8 }}>
      <label htmlFor="g-at" className="fixed muted" style={{ margin: 0 }}>⏪ time-travel the graph</label>
      <input
        id="g-at" type="range" min={0} max={1000} value={value}
        onChange={(e) => {
          const v = +e.target.value
          setScrub(v >= 1000 ? null : lo + ((hi - lo) * v) / 1000)
        }}
      />
      <span className="fixed muted" style={{ minWidth: 80 }}>{at == null ? 'live' : isoDay(at)}</span>
      <button className="small" onClick={() => setScrub(null)} disabled={at == null}>live</button>
    </div>
  )
}
