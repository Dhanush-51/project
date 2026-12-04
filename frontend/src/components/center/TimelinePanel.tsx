import { useEffect, useMemo, useState } from 'react'
import type { Memory } from '../../api/types'
import { stateColor } from '../../lib/colors'
import { isoDay, laneOf } from '../../lib/format'
import { isVisible } from '../../lib/visibility'
import { useElementSize } from '../../hooks/useElementSize'
import { useStore } from '../../store/useStore'

const DAY = 864e5
const LEFT = 170
const ROW = 46

interface Bar { m: Memory; x1: number; x2: number; ghost: boolean; holds: boolean }

export function TimelinePanel() {
  const snap = useStore((s) => s.snap)
  const showAll = useStore((s) => s.showAll)
  const pick = useStore((s) => s.pick)
  const [subj, setSubj] = useState('')
  const [pos, setPos] = useState(1000)
  const [wrapRef, size] = useElementSize<HTMLDivElement>()

  useEffect(() => {
    if (!snap) return
    if (!snap.entities.some((e) => e.key === subj)) setSubj(snap.entities[0]?.key ?? '')
  }, [snap, subj])

  const view = useMemo(() => {
    if (!snap || !subj) return null
    const ms = snap.memories.filter((m) => m.subject === subj && isVisible(m, showAll))
    if (!ms.length) return null
    const now = Date.parse(snap.now)
    const t = (s: string) => Date.parse(s)
    const starts = ms.map((m) => t(m.valid_from ?? m.recorded_at))
    const hi = Math.max(now, ...ms.filter((m) => m.valid_to).map((m) => t(m.valid_to!)), ...starts) + DAY * 20
    const lo = Math.min(...starts) - DAY * 20
    const span = hi - lo
    const asof = lo + (span * pos) / 1000
    const lanes = [...new Set(ms.map(laneOf))]
    return { ms, now, lo, hi, span, asof, lanes }
  }, [snap, subj, showAll, pos])

  if (!snap) return null
  if (!view) {
    return (
      <div className="scroll-body" style={{ overflow: 'auto', flex: 1 }} ref={wrapRef}>
        <TimelineControls snap={snap} subj={subj} setSubj={setSubj} pos={pos} setPos={setPos} asof={null} />
        <div className="empty">No memories for this entity.</div>
      </div>
    )
  }

  const { ms, now, lo, hi, span, asof, lanes } = view
  const W = Math.max(360, size.width - 4)
  const R = W - 20
  const H = lanes.length * ROW + 44
  const X = (v: number) => LEFT + ((v - lo) / span) * (R - LEFT)
  const holdsAt = (m: Memory) => {
    const f = m.valid_from ? Date.parse(m.valid_from) : lo
    const e = m.valid_to ? Date.parse(m.valid_to) : Infinity
    return asof >= f && asof < e && (m.status === 'active' || m.status === 'disputed')
  }

  const bars = new Map<string, Bar[]>()
  for (const m of ms) {
    const f = m.valid_from ? Date.parse(m.valid_from) : lo
    const e = m.valid_to ? Date.parse(m.valid_to) : Math.max(now, f + DAY)
    const x1 = X(f)
    const b: Bar = { m, x1, x2: Math.max(x1 + 6, X(e)), ghost: m.state === 'rejected' || m.state === 'invalidated', holds: holdsAt(m) }
    const lane = laneOf(m)
    bars.set(lane, [...(bars.get(lane) ?? []), b])
  }

  const years: number[] = []
  for (let y = new Date(lo).getUTCFullYear(); y <= new Date(hi).getUTCFullYear() + 1; y++) {
    const x = X(Date.UTC(y, 0, 1))
    if (x >= LEFT && x <= R) years.push(y)
  }

  const believed = new Map<string, Memory[]>()
  ms.filter(holdsAt).forEach((m) => believed.set(laneOf(m), [...(believed.get(laneOf(m)) ?? []), m]))

  return (
    <div className="scroll-body" style={{ overflow: 'auto', flex: 1 }} ref={wrapRef}>
      <TimelineControls snap={snap} subj={subj} setSubj={setSubj} pos={pos} setPos={setPos} asof={asof} />
      <div className="timeline-svg">
        <svg width={W} height={H} role="img" aria-label="Timeline of beliefs for the selected entity">
          {years.map((y) => (
            <g key={y}>
              <line x1={X(Date.UTC(y, 0, 1))} x2={X(Date.UTC(y, 0, 1))} y1={6} y2={H - 24} stroke="var(--line)" />
              {Math.abs(X(Date.UTC(y, 0, 1)) - X(now)) > 40 && (
                <text x={X(Date.UTC(y, 0, 1)) + 3} y={H - 8} fontSize={11} fill="var(--muted)">{y}</text>
              )}
            </g>
          ))}
          {lanes.map((ln, i) => {
            const y = 12 + i * ROW
            return (
              <g key={ln}>
                <text x={4} y={y + 20} fontSize={12} fill="var(--muted)">{ln.slice(0, 26)}</text>
                {(bars.get(ln) ?? []).map(({ m, x1, x2, ghost, holds }) => {
                  const col = stateColor(m.state)
                  const yy = ghost ? y + 32 : y
                  const hh = ghost ? 11 : 30
                  const label = (ghost ? (m.state === 'rejected' ? 'rejected: ' : 'wrong: ') : '') +
                    m.value.slice(0, Math.max(3, Math.floor((x2 - x1) / (ghost ? 5 : 7))))
                  return (
                    <g key={m.id} onClick={() => void pick(m.id)} style={{ cursor: 'pointer' }}>
                      <title>{`${m.value} · ${m.state} · conf ${m.confidence} · ${(m.valid_from ?? 'unknown start').slice(0, 10)} → ${(m.valid_to ?? 'now').slice(0, 10)}`}</title>
                      <rect
                        x={x1} y={yy} width={x2 - x1} height={hh} rx={ghost ? 4 : 6} fill={col}
                        fillOpacity={m.state === 'current' ? 0.9 : m.state === 'historical' ? 0.45 : ghost ? 0.18 : 0.5}
                        stroke={holds ? 'var(--text)' : col} strokeWidth={holds ? 3 : 1.2} strokeDasharray={ghost ? '4 3' : undefined}
                      />
                      <text
                        x={x1 + 6} y={yy + (ghost ? 9 : 19)} fontSize={ghost ? 9 : 12} fontWeight={600} fill="var(--text)"
                        textDecoration={ghost ? 'line-through' : undefined}
                      >{label}</text>
                    </g>
                  )
                })}
              </g>
            )
          })}
          <line x1={X(now)} x2={X(now)} y1={4} y2={H - 24} stroke="#d64545" strokeDasharray="3 3" />
          <text x={X(now) - 10} y={H - 8} fontSize={11} fill="#d64545">now</text>
          <line x1={X(asof)} x2={X(asof)} y1={0} y2={H - 24} stroke="var(--accent)" strokeWidth={2} />
        </svg>
      </div>
      <div className="note" aria-live="polite">
        <b>Believed true on {isoDay(asof)}:</b>
        <br />
        {believed.size === 0
          ? <span className="muted">nothing valid at that date</span>
          : [...believed.entries()].map(([k, v]) => (
              <div key={k}>{k}: <b>{v.map((m) => m.value + (m.status === 'disputed' ? ' (disputed)' : '')).join(' / ')}</b></div>
            ))}
      </div>
    </div>
  )
}

function TimelineControls(p: {
  snap: NonNullable<ReturnType<typeof useStore.getState>['snap']>
  subj: string; setSubj: (s: string) => void; pos: number; setPos: (n: number) => void; asof: number | null
}) {
  return (
    <div className="row" style={{ marginBottom: 8 }}>
      <label htmlFor="tl-subj" className="sr-only">Entity</label>
      <select id="tl-subj" value={p.subj} onChange={(e) => p.setSubj(e.target.value)}>
        {p.snap.entities.map((e) => <option key={e.key} value={e.key}>{e.name}</option>)}
      </select>
      <div style={{ flex: 2 }}>
        <label htmlFor="tl-asof" className="sr-only">As-of date</label>
        <input id="tl-asof" type="range" min={0} max={1000} value={p.pos} onChange={(e) => p.setPos(+e.target.value)} />
      </div>
      <div className="muted fixed" style={{ minWidth: 140 }}>as of <b>{p.asof != null ? isoDay(p.asof) : '—'}</b></div>
    </div>
  )
}
