import { useState } from 'react'
import { trustColor } from '../../lib/format'
import { useStore } from '../../store/useStore'

export function SourcesPanel() {
  const sources = useStore((s) => s.snap?.sources ?? [])
  const register = useStore((s) => s.registerSource)
  const [name, setName] = useState('')
  const [trust, setTrust] = useState(0.6)
  const [kind, setKind] = useState('human')

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    void register(name.trim(), trust, kind)
    setName('')
  }
  const edit = (n: string, t: number, k: string) => { setName(n); setTrust(t); setKind(k) }

  return (
    <section className="card grow-card" aria-labelledby="src-h">
      <h2 id="src-h" className="card-title">Source reliability <small className="muted">(learned)</small></h2>
      <div className="scroll-body">
        {sources.length === 0 && <div className="empty">No sources yet.</div>}
        {sources.map((s) => (
          <div className="src" key={s.name}>
            <button type="button" className="src-name" onClick={() => edit(s.name, s.prior, s.kind)}
              title={`${s.kind} · prior ${s.prior.toFixed(2)} · confirmed ${s.confirmed} · contradicted ${s.contradicted} — click to edit`}>{s.name}</button>
            <div className="bar" role="img" aria-label={`trust ${s.trust.toFixed(2)}`}>
              <i style={{ width: `${s.trust * 100}%`, background: trustColor(s.trust) }} />
            </div>
            <b>{s.trust.toFixed(2)}</b>
          </div>
        ))}
      </div>
      <form className="src-form" onSubmit={submit}>
        <div className="label" style={{ marginTop: 0 }}>Register / re-prior a source</div>
        <div className="row">
          <input aria-label="Source name" placeholder="name" list="srcs" value={name}
            onChange={(e) => { setName(e.target.value); const m = sources.find((s) => s.name === e.target.value); if (m) { setTrust(m.prior); setKind(m.kind) } }} />
          <select aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value)} style={{ maxWidth: 90 }}>
            {['human', 'system', 'doc', 'chat', 'unknown'].map((k) => <option key={k}>{k}</option>)}
          </select>
        </div>
        <div className="row" style={{ marginTop: 6 }}>
          <input aria-label="Prior trust" type="range" min={0} max={1} step={0.05} value={trust} onChange={(e) => setTrust(+e.target.value)} />
          <span className="fixed" style={{ minWidth: 34 }}>{trust.toFixed(2)}</span>
          <button className="small primary" type="submit" disabled={!name.trim()}>Save</button>
        </div>
      </form>
    </section>
  )
}
