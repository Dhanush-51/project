import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { CalibrationReport } from '../../api/types'
import { ReliabilityDiagram } from './ReliabilityDiagram'

// Report is cached for the session: the first call simulates noisy worlds and takes a few seconds.
const cache = new Map<number, CalibrationReport>()

export function CalibrationPanel() {
  const [worlds, setWorlds] = useState(12)
  const [data, setData] = useState<CalibrationReport | null>(cache.get(12) ?? null)
  const [err, setErr] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const seq = useRef(0)

  const load = (w: number, force = false) => {
    const hit = cache.get(w)
    if (hit && !force) { setData(hit); setErr(null); return }
    const id = ++seq.current
    setLoading(true)
    setErr(null)
    api.calibration(w)
      .then((r) => { cache.set(w, r); if (id === seq.current) setData(r) })
      .catch((e: Error) => { if (id === seq.current) setErr(e.message) })
      .finally(() => { if (id === seq.current) setLoading(false) })
  }
  useEffect(() => { load(worlds) }, [worlds])

  return (
    <div className="scroll-body cal" style={{ flex: 1, overflow: 'auto' }}>
      <div className="row" style={{ marginBottom: 8 }}>
        <p className="hint" style={{ flex: 2 }}>
          How far to trust the percentages: predicted probability vs. how often answers were actually right, on held-out simulated worlds.
        </p>
        <div className="fixed">
          <label htmlFor="cal-w" style={{ margin: 0 }}>Worlds</label>
          <select id="cal-w" value={worlds} onChange={(e) => setWorlds(+e.target.value)} disabled={loading}>
            {[6, 12, 24].map((w) => <option key={w} value={w}>{w}</option>)}
          </select>
        </div>
        <button className="small fixed" onClick={() => load(worlds, true)} disabled={loading}>Re-run</button>
      </div>

      {loading && (
        <div className="note" role="status" aria-live="polite">
          <div className="skeleton" style={{ height: 8, marginBottom: 8 }} />
          Simulating {worlds} noisy worlds… the first run takes a few seconds.
        </div>
      )}
      {err && <div className="note" role="alert">⚠ {err}</div>}

      {data && (
        <div style={{ opacity: loading ? 0.5 : 1 }}>
          <div className="note cal-caveat" role="note"><b>Caveat:</b> {data.note}.</div>
          <div className="cal-grid">
            <div>
              <ReliabilityDiagram raw={data.raw.bins} calibrated={data.calibrated.bins} />
              <div className="legend" style={{ justifyContent: 'center' }}>
                <span><i style={{ borderColor: 'var(--disp)' }} />raw confidence</span>
                <span><i style={{ borderColor: 'var(--cur)' }} />calibrated probability</span>
                <span><i className="dashed" style={{ borderColor: 'var(--text)' }} />perfect</span>
                <span>dot size ∝ answers in bin</span>
              </div>
            </div>
            <div>
              <table className="cal-table" aria-label="Calibration error">
                <thead><tr><th /><th>ECE ↓</th><th>Brier ↓</th></tr></thead>
                <tbody>
                  <tr><th scope="row">Raw confidence</th><td><span className="chip alert">{data.raw.ece.toFixed(3)}</span></td><td><span className="chip alert">{data.raw.brier.toFixed(3)}</span></td></tr>
                  <tr><th scope="row">Calibrated</th><td><span className="chip ok">{data.calibrated.ece.toFixed(3)}</span></td><td><span className="chip ok">{data.calibrated.brier.toFixed(3)}</span></td></tr>
                </tbody>
              </table>
              <p className="hint" style={{ marginTop: 6 }}>
                {data.n} held-out answers · overall accuracy {(data.accuracy * 100).toFixed(1)}% · no-skill Brier {data.brier_no_skill.toFixed(3)}
              </p>
              <h4 className="cal-h">Selective answering</h4>
              <table className="cal-table" aria-label="Coverage versus accuracy">
                <thead><tr><th>Answer only if confidence ≥</th><th>Coverage</th><th>Accuracy</th></tr></thead>
                <tbody>
                  {data.selective.map((r) => (
                    <tr key={r.min_confidence}>
                      <td>{r.min_confidence.toFixed(1)}</td>
                      <td>{(r.coverage * 100).toFixed(0)}%</td>
                      <td><b>{(r.accuracy * 100).toFixed(1)}%</b></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
