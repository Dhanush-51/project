export const CAL_TIP =
  'Calibrated chance this is correct. Calibrated on simulated noisy streams — not guaranteed on your data.'

export const probColor = (p: number): string => (p >= 0.8 ? 'var(--cur)' : p >= 0.5 ? 'var(--disp)' : 'var(--rej)')
export const pct = (p: number): string => `${Math.round(p * 100)}%`

/** Headline figure: calibrated probability, with the raw (over-confident) evidence strength as a small detail. */
export function ProbabilityBadge({ p, raw, label }: { p: number; raw?: number | null; label?: string }) {
  const rawTxt = raw != null ? ` Raw evidence confidence: ${raw.toFixed(2)}${label ? ` (${label})` : ''}.` : ''
  return (
    <span className="badge prob" style={{ background: probColor(p) }} title={CAL_TIP + rawTxt}>
      ~{pct(p)} likely correct
    </span>
  )
}

/** Bar for a fact: width and headline are the calibrated probability; raw confidence is the tooltip + small text. */
export function ProbBar({ p, raw }: { p: number; raw: number }) {
  return (
    <div className="row" style={{ margin: '4px 0' }} title={`${CAL_TIP} Raw evidence confidence: ${raw.toFixed(2)}.`}>
      <div className="bar" role="img" aria-label={`about ${pct(p)} likely correct, raw confidence ${raw.toFixed(2)}`}>
        <i style={{ width: `${Math.max(0, Math.min(1, p)) * 100}%`, background: probColor(p) }} />
      </div>
      <span className="fixed prob-text">
        <b>~{pct(p)}</b> <span className="muted">· evidence {raw.toFixed(2)}</span>
      </span>
    </div>
  )
}
