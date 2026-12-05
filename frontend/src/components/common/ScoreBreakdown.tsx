import type { Scores } from '../../api/types'
import { signed } from '../../lib/format'

const REJECT_T = -0.6
const REPLACE_T = 1
const PARTS = [
  { key: 'time', label: 'recency', color: 'var(--plan)' },
  { key: 'marker', label: 'explicit change', color: 'var(--purple)' },
  { key: 'trust', label: 'evidence', color: 'var(--resolve)' },
] as const

const W = 320
const H = 66
const PAD = 8

/** Waterfall of how a conflict score was built (recency + explicit-change wording + evidence gap = total). */
export function ScoreBreakdown({ scores }: { scores: Partial<Scores> | undefined }) {
  if (!scores || scores.score === undefined) return null
  const vals = PARTS.map((p) => scores[p.key] ?? 0)
  const cum = [0]
  vals.forEach((v, i) => cum.push(cum[i] + v))
  const lo = Math.min(REJECT_T, ...cum) - 0.4
  const hi = Math.max(REPLACE_T, ...cum) + 0.4
  const X = (v: number) => PAD + ((v - lo) / (hi - lo)) * (W - 2 * PAD)
  const total = scores.score
  const verdict = total >= REPLACE_T ? 'REPLACE' : total <= REJECT_T ? 'REJECT' : 'DISPUTE'
  return (
    <figure className="sb" aria-label={`Score breakdown: ${PARTS.map((p, i) => `${p.label} ${signed(vals[i])}`).join(', ')}, total ${signed(total)} gives ${verdict}`}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-hidden="true">
        <rect x={PAD} y={22} width={W - 2 * PAD} height={16} rx={4} fill="var(--soft)" />
        {[0, REJECT_T, REPLACE_T].map((t) => (
          <line key={t} x1={X(t)} x2={X(t)} y1={t === 0 ? 20 : 14} y2={t === 0 ? 40 : 40} stroke={t === 0 ? 'var(--muted)' : 'var(--text)'} strokeWidth={t === 0 ? 1 : 1.5} strokeDasharray={t === 0 ? '2 2' : undefined} />
        ))}
        <text x={X(REJECT_T)} y={10} fontSize={9} textAnchor="middle" fill="var(--muted)">reject ≤ −0.6</text>
        <text x={X(REPLACE_T)} y={10} fontSize={9} textAnchor="middle" fill="var(--muted)">replace ≥ 1.0</text>
        {PARTS.map((p, i) => {
          const a = X(Math.min(cum[i], cum[i + 1]))
          const b = X(Math.max(cum[i], cum[i + 1]))
          return <rect key={p.key} x={a} y={24} width={Math.max(1.5, b - a)} height={12} fill={p.color} fillOpacity={0.85} />
        })}
        <path d={`M${X(total)} 40 l-4 7 h8 z`} fill="var(--text)" />
        <text x={X(total)} y={H - 6} fontSize={10} fontWeight={700} textAnchor="middle" fill="var(--text)" style={{ paintOrder: 'stroke' }}>
          = {signed(total)}
        </text>
      </svg>
      <figcaption className="sb-legend">
        {PARTS.map((p, i) => (
          <span key={p.key}><i style={{ background: p.color }} />{p.label} <b>{signed(vals[i])}</b></span>
        ))}
        <span className="sb-verdict">→ <b>{verdict}</b></span>
      </figcaption>
    </figure>
  )
}
