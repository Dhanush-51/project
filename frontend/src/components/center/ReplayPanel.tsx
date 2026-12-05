import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { ReplayIndex, ReplayState } from '../../api/types'
import { day } from '../../lib/format'
import type { GraphEntity, GraphMemory } from '../../lib/graphTypes'
import { useDebounced } from '../../hooks/useDebounced'
import { useStore } from '../../store/useStore'
import { Badge } from '../common/Badge'
import { ScoreBreakdown } from '../common/ScoreBreakdown'
import { GraphCanvas } from './GraphCanvas'

const SPEEDS = [0.5, 1, 2, 4]

/** Decision replay: scrub or play through every operation and watch the graph — and the scores — evolve. */
export function ReplayPanel() {
  const ns = useStore((s) => s.ns)
  const revision = useStore((s) => s.snap?.n_decisions)
  const [index, setIndex] = useState<ReplayIndex | null>(null)
  const [pos, setPos] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [state, setState] = useState<ReplayState | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const cache = useRef(new Map<string, ReplayState>())
  const pulse = useRef<Record<string, number>>({})
  const follow = useRef(true)
  const pulses = useCallback(() => pulse.current, [])

  // Step list. When new statements arrive and the user is at the end, stay at the end.
  useEffect(() => {
    let live = true
    cache.current.clear()
    api.replayIndex()
      .then((r) => {
        if (!live) return
        setIndex(r)
        setPos((p) => (follow.current ? Math.max(0, r.total - 1) : Math.min(p, Math.max(0, r.total - 1))))
        setErr(null)
      })
      .catch((e: Error) => { if (live) setErr(e.message) })
    return () => { live = false }
  }, [ns, revision])

  const total = index?.total ?? 0
  const wanted = useDebounced(pos, 110)

  useEffect(() => {
    if (!total) return
    const key = `${ns}:${revision}:${wanted}`
    const hit = cache.current.get(key)
    const show = (r: ReplayState) => {
      const t = performance.now()
      pulse.current = Object.fromEntries((r.changed ?? []).map((id) => [id, t]))
      setState(r)
    }
    if (hit) return show(hit)
    let live = true
    api.replayStep(wanted)
      .then((r) => { cache.current.set(key, r); if (live) { show(r); setErr(null) } })
      .catch((e: Error) => { if (live) setErr(e.message) })
    return () => { live = false }
  }, [wanted, total, ns, revision])

  // Playback
  useEffect(() => {
    if (!playing || !total) return
    const t = setInterval(() => {
      setPos((p) => {
        if (p >= total - 1) { setPlaying(false); return p }
        return p + 1
      })
    }, 1500 / speed)
    return () => clearInterval(t)
  }, [playing, speed, total])

  const move = (p: number) => { follow.current = p >= total - 1; setPos(Math.max(0, Math.min(total - 1, p))) }

  const memories = useMemo<GraphMemory[]>(
    () => (state?.memories ?? []).map((m) => ({ ...m })),
    [state],
  )
  const entities = useMemo<GraphEntity[]>(() => {
    const seen = new Map<string, string>()
    memories.forEach((m) => seen.set(m.subject, m.display_subject))
    return [...seen].map(([key, name]) => ({ key, name }))
  }, [memories])
  const edges = useMemo(() => state?.edges ?? [], [state])

  if (index && total === 0) {
    return <div className="empty">Replay records each new statement; add one or run the demo, then scrub back through how memory decided.</div>
  }
  const cur = index?.steps[pos]
  return (
    <div className="replay">
      {err && <div className="note" role="alert">⚠ {err}</div>}
      <div className="row replay-bar">
        <button className="small fixed" onClick={() => move(pos - 1)} disabled={pos <= 0} aria-label="Previous step">⏮</button>
        <button className={`small fixed${playing ? ' live' : ''}`} onClick={() => { if (!playing && pos >= total - 1) move(0); setPlaying((p) => !p) }} aria-pressed={playing} disabled={!total}>
          {playing ? '⏸ Pause' : '▶ Play'}
        </button>
        <button className="small fixed" onClick={() => move(pos + 1)} disabled={pos >= total - 1} aria-label="Next step">⏭</button>
        <label htmlFor="rp-step" className="sr-only">Replay step</label>
        <input id="rp-step" type="range" min={0} max={Math.max(0, total - 1)} value={pos} onChange={(e) => { setPlaying(false); move(+e.target.value) }} disabled={!total} />
        <span className="fixed muted" style={{ minWidth: 70 }}>{total ? `step ${pos + 1} / ${total}` : '—'}</span>
        <label htmlFor="rp-speed" className="sr-only">Speed</label>
        <select id="rp-speed" className="fixed" value={speed} onChange={(e) => setSpeed(+e.target.value)} style={{ width: 'auto' }}>
          {SPEEDS.map((v) => <option key={v} value={v}>{v}×</option>)}
        </select>
      </div>
      <div className="replay-label" aria-live="polite">
        {cur ? (
          <>
            <span className="muted">{day(cur.at)} · {cur.source}</span>{' '}
            {cur.actions.map((a, i) => <Badge key={i} kind={a} />)}{' '}
            <b>{cur.label || '(operation)'}</b>
          </>
        ) : 'Loading…'}
      </div>
      <div className="replay-body">
        <div className="replay-graph">
          <GraphCanvas
            cacheKey={`replay:${ns}`}
            entities={entities}
            memories={memories}
            edges={edges}
            pulses={pulses}
            emptyText="Nothing existed yet at this step."
          />
        </div>
        <div className="replay-decisions" aria-label="Decisions at this step">
          <h3 className="mini-h">Decisions at this step</h3>
          {(state?.decisions ?? []).length === 0 && <div className="empty">This operation produced no decisions.</div>}
          {(state?.decisions ?? []).map((d) => (
            <div className="log" key={d.id}>
              <Badge kind={d.action} /> <span className="t">{d.text}</span>
              <div className="meta">{d.source} · {day(d.at)}{d.memory_id ? ` · ${d.memory_id}` : ''}</div>
              <ScoreBreakdown scores={d.scores} />
              <ul>{d.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
