import type { Counterfactual } from '../../api/types'

const ROWS = [
  { key: 'dispute', label: 'Open a dispute' },
  { key: 'replace', label: 'Replace it' },
] as const
const COLS = [
  { key: 'plain', label: 'Plain report' },
  { key: 'change', label: 'Explicit change report' },
] as const

/** "What would flip this?" — minimum source trust per outcome, from the engine's own scoring. */
export function CounterfactualPanel({ cf }: { cf: Counterfactual }) {
  return (
    <section className="cf" aria-label="What would flip this?">
      <h3>WHAT WOULD FLIP THIS?</h3>
      {!cf.applicable || !cf.thresholds ? (
        <div className="muted">{cf.reason ?? 'Not applicable to this memory.'}</div>
      ) : (
        <>
          <div className="cf-grid" role="table" aria-label="Minimum source trust by outcome and report type">
            <div role="row" className="cf-row cf-head">
              <span role="columnheader" />
              {COLS.map((c) => <span role="columnheader" key={c.key}>{c.label}</span>)}
            </div>
            {ROWS.map((r) => (
              <div role="row" className="cf-row" key={r.key}>
                <span role="rowheader" className="cf-label">{r.label}</span>
                {COLS.map((c) => {
                  const t = cf.thresholds![r.key][c.key]
                  const who = cf.sources?.[`${r.key}_${c.key}` as const] ?? []
                  return (
                    <span role="cell" className="cf-cell" key={c.key}>
                      {t == null ? <b className="muted">unreachable</b> : <b>trust ≥ {t.toFixed(2)}</b>}
                      <span className="cf-chips">
                        {t != null && who.length === 0 && <span className="muted">no known source</span>}
                        {who.map((n) => <span className="chip" key={n}>{n}</span>)}
                      </span>
                    </span>
                  )
                })}
              </div>
            ))}
          </div>
          {cf.caveat && <div className="muted cf-caveat">{cf.caveat}</div>}
        </>
      )}
    </section>
  )
}
