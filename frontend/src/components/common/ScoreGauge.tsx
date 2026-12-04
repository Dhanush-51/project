import type { Scores } from '../../api/types'
import { signed } from '../../lib/format'

const LO = -3
const HI = 4
const REJECT_T = -0.6
const REPLACE_T = 1
const pos = (v: number) => Math.max(0, Math.min(100, ((v - LO) / (HI - LO)) * 100))

/** Where a conflict score landed: below −0.6 REJECT, between DISPUTE, above +1.0 REPLACE. */
export function ScoreGauge({ scores }: { scores: Partial<Scores> | undefined }) {
  if (!scores || scores.score === undefined) return null
  const a = pos(REJECT_T)
  const b = pos(REPLACE_T)
  return (
    <div className="gauge" title="score = recency + explicit-change language + evidence-strength gap">
      <div
        className="gz"
        style={{ background: `linear-gradient(90deg,var(--rej) 0 ${a}%,var(--disp) ${a}% ${b}%,var(--cur) ${b}% 100%)` }}
      />
      <div className="gm" style={{ left: `${pos(scores.score)}%` }} />
      <div className="gl">
        <span style={{ width: `${a}%` }}>REJECT</span>
        <span style={{ width: `${b - a}%` }}>DISPUTE</span>
        <span style={{ width: `${100 - b}%` }}>REPLACE</span>
      </div>
      <div className="gp">
        recency {signed(scores.time ?? 0)} · explicit {signed(scores.marker ?? 0)} · evidence {signed(scores.trust ?? 0)} ={' '}
        <b>{signed(scores.score)}</b>
      </div>
    </div>
  )
}
