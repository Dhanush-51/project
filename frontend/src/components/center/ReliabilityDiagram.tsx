import type { CalBin } from '../../api/types'

const S = 300
const PAD = 38
const plot = S - PAD - 12
const X = (v: number) => PAD + v * plot
const Y = (v: number) => S - PAD - v * plot
const TICKS = [0, 0.25, 0.5, 0.75, 1]

function Series({ bins, color, name, maxN }: { bins: CalBin[]; color: string; name: string; maxN: number }) {
  const pts = bins.filter((b) => b.n > 0).sort((a, b) => a.mean_confidence - b.mean_confidence)
  return (
    <g>
      <polyline points={pts.map((b) => `${X(b.mean_confidence)},${Y(b.accuracy)}`).join(' ')} fill="none" stroke={color} strokeWidth={1.5} opacity={0.6} />
      {pts.map((b, i) => (
        <circle key={i} cx={X(b.mean_confidence)} cy={Y(b.accuracy)} r={3 + 7 * Math.sqrt(b.n / maxN)} fill={color} fillOpacity={0.55} stroke={color}>
          <title>{`${name}: predicted ${b.mean_confidence.toFixed(2)} → observed ${b.accuracy.toFixed(2)} (n=${b.n})`}</title>
        </circle>
      ))}
    </g>
  )
}

/** Reliability diagram: a perfectly calibrated system lies on the diagonal. */
export function ReliabilityDiagram({ raw, calibrated }: { raw: CalBin[]; calibrated: CalBin[] }) {
  const maxN = Math.max(1, ...raw.map((b) => b.n), ...calibrated.map((b) => b.n))
  return (
    <svg viewBox={`0 0 ${S} ${S}`} className="reliability" role="img" aria-label="Reliability diagram: predicted probability against observed accuracy, raw and calibrated">
      {TICKS.map((t) => (
        <g key={t}>
          <line x1={X(t)} x2={X(t)} y1={Y(0)} y2={Y(1)} stroke="var(--line)" />
          <line x1={X(0)} x2={X(1)} y1={Y(t)} y2={Y(t)} stroke="var(--line)" />
          <text x={X(t)} y={S - PAD + 14} fontSize={10} textAnchor="middle" fill="var(--muted)">{t}</text>
          <text x={PAD - 6} y={Y(t) + 3} fontSize={10} textAnchor="end" fill="var(--muted)">{t}</text>
        </g>
      ))}
      <line x1={X(0)} y1={Y(0)} x2={X(1)} y2={Y(1)} stroke="var(--text)" strokeDasharray="4 4" opacity={0.6} />
      <Series bins={raw} color="var(--disp)" name="raw" maxN={maxN} />
      <Series bins={calibrated} color="var(--cur)" name="calibrated" maxN={maxN} />
      <text x={X(0.5)} y={S - 6} fontSize={11} textAnchor="middle" fill="var(--muted)">mean predicted</text>
      <text transform={`translate(11 ${Y(0.5)}) rotate(-90)`} fontSize={11} textAnchor="middle" fill="var(--muted)">observed accuracy</text>
    </svg>
  )
}
