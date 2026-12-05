import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { CompareReport, CompareRow } from '../../api/types'
import { day } from '../../lib/format'
import { useStore } from '../../store/useStore'

function Naive({ value, differs, label }: { value: string | null; differs: boolean; label: string }) {
  if (value == null) return <td className="cmp-cell muted">— <span className="sr-only">no value</span></td>
  return (
    <td className={`cmp-cell${differs ? ' differs' : ''}`}>
      <b>{value}</b>
      {differs && <span className="cmp-flag" title={`${label} disagrees with MemoryMesh`}><span aria-hidden="true">≠</span> differs</span>}
    </td>
  )
}

function Row({ r }: { r: CompareRow }) {
  const mm = r.memorymesh
  const bad = r.differs.overwrite || r.differs.latest
  return (
    <>
      <tr className={bad ? 'cmp-row bad' : 'cmp-row'}>
        <th scope="row" className="cmp-key">
          {r.entity} <span className="muted">· {r.pretty_attribute}</span>
        </th>
        <td className="cmp-cell mm">
          {mm.value != null ? <b>{mm.value}</b> : <span className="muted">—</span>}{' '}
          <span className={`badge b-${mm.state}`}>{mm.state}</span>
          {mm.confidence != null && <span className="muted"> · {mm.confidence.toFixed(2)}</span>}
          {mm.note && <div className="muted cmp-note">{mm.note}</div>}
        </td>
        <Naive value={r.overwrite.value} differs={r.differs.overwrite} label="Overwrite memory" />
        <Naive value={r.latest.value} differs={r.differs.latest} label="Latest-timestamp log" />
      </tr>
      {r.why.length > 0 && (
        <tr className="cmp-why">
          <td colSpan={4}>
            <ul>{r.why.map((w, i) => <li key={i}>{w}</li>)}</ul>
          </td>
        </tr>
      )}
    </>
  )
}

/** The same statements through two naive memories vs. MemoryMesh: where do they disagree, and why? */
export function ComparePanel() {
  const revision = useStore((s) => s.snap?.n_decisions)
  const now = useStore((s) => s.snap?.now)
  const empty = useStore((s) => (s.snap ? s.snap.memories.length === 0 : false))
  const [asOf, setAsOf] = useState('')
  const [data, setData] = useState<CompareReport | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let live = true
    setBusy(true)
    api.compare(asOf || null)
      .then((r) => { if (live) { setData(r); setErr(null) } })
      .catch((e: Error) => { if (live) setErr(e.message) })
      .finally(() => { if (live) setBusy(false) })
    return () => { live = false }
  }, [asOf, revision, now])

  const s = data?.summary
  return (
    <div className="scroll-body cmp" style={{ flex: 1, overflow: 'auto' }}>
      <div className="row" style={{ marginBottom: 8 }}>
        <p className="hint" style={{ flex: 3 }}>
          The same statements, replayed through an <b>overwrite memory</b> (“last message wins”) and a <b>latest-timestamp log</b>,
          next to MemoryMesh.
        </p>
        <div className="fixed">
          <label htmlFor="cmp-asof" style={{ margin: 0 }}>As of</label>
          <input id="cmp-asof" type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
        </div>
        {asOf && <button className="small fixed" onClick={() => setAsOf('')}>now</button>}
      </div>
      {asOf && (
        <div className="note">
          Time travel to {asOf}: MemoryMesh and the timestamp log answer as of that date. An overwrite memory only stores the
          last message, so it <b>cannot</b> answer as-of questions — its column always shows its latest value.
        </div>
      )}
      {err && <div className="note" role="alert">⚠ {err}</div>}
      {empty ? (
        <div className="empty">No memories yet — add a statement or run the demo, then compare against naive memories.</div>
      ) : data && s && (
        <div style={{ opacity: busy ? 0.6 : 1 }} aria-busy={busy}>
          <div className="cmp-banner" role="status">
            Naive memories disagree with MemoryMesh on <b>{s.either_differs} of {s.slots}</b> facts
            {' '}(overwrite: {s.overwrite_differs}, timestamp log: {s.latest_differs}).
            MemoryMesh preserved history for <b>{s.history_preserved}</b>.
            <span className="muted"> As of {day(data.as_of)}.</span>
          </div>
          <div className="table-wrap">
            <table className="cmp-table">
              <thead>
                <tr>
                  <th scope="col">Entity · attribute</th>
                  <th scope="col">MemoryMesh</th>
                  <th scope="col">Overwrite memory<div className="muted th-sub">“last message wins”</div></th>
                  <th scope="col">Latest-timestamp log<div className="muted th-sub">newest date wins</div></th>
                </tr>
              </thead>
              <tbody>{data.rows.map((r) => <Row key={`${r.entity}|${r.attribute}`} r={r} />)}</tbody>
            </table>
          </div>
          <div className="note cal-caveat" role="note"><b>Caveat:</b> {data.note}</div>
        </div>
      )}
    </div>
  )
}
