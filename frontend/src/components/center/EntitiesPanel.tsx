import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { AliasesResponse, AliasResult, FindResult } from '../../api/types'
import { useStore } from '../../store/useStore'

const CONFIDENT = 0.55
const pct = (v: number) => `${Math.round(v * 100)}%`

function MergeResult({ r }: { r: AliasResult }) {
  return (
    <div className={`note ${r.conflicts > 0 ? 'cal-caveat' : ''}`} role="status">
      ✓ “{r.alias}” is now another name for <b>{r.target}</b>; {r.moved} memor{r.moved === 1 ? 'y' : 'ies'} moved.
      {r.conflicts > 0 && (
        <div className="warn" style={{ marginTop: 4 }}>
          ⚠ {r.conflicts} conflict{r.conflicts === 1 ? '' : 's'}: two values for the same attribute now collide and were
          marked <b>disputed</b>. Check the Review queue or ask about {r.target}.
        </div>
      )}
    </div>
  )
}

function FindBox() {
  const [q, setQ] = useState('')
  const [res, setRes] = useState<FindResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const go = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!q.trim()) return
    setBusy(true)
    try { setRes(await api.find(q.trim(), 5)); setErr(null) } catch (x) { setErr((x as Error).message) }
    setBusy(false)
  }
  return (
    <section className="ent-sec" aria-labelledby="find-h">
      <h3 id="find-h" className="mini-h">Find entity from a description</h3>
      <form className="row" onSubmit={(e) => void go(e)}>
        <label htmlFor="find-q" className="sr-only">Description</label>
        <input id="find-q" placeholder="that box in Dublin" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="small primary" type="submit" disabled={busy || !q.trim()}>Find</button>
      </form>
      {err && <div className="note" role="alert">⚠ {err}</div>}
      {res && (
        <ol className="find-list" aria-live="polite">
          {res.matches.length === 0 && <li className="muted">No candidates.</li>}
          {res.matches.map((m, i) => (
            <li key={m.entity}>
              <b>{m.name}</b> <span className="muted">similarity {m.score.toFixed(2)}</span>{' '}
              {m.score < CONFIDENT
                ? <span className="chip alert">not a confident match</span>
                : i === 0 && <span className="chip ok">confident</span>}
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

/** Entities, their aliases, what the fuzzy matcher merged on its own, and look-alikes worth a human's glance. */
export function EntitiesPanel() {
  const revision = useStore((s) => s.snap?.n_decisions)
  const refresh = useStore((s) => s.refresh)
  const [data, setData] = useState<AliasesResponse | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [result, setResult] = useState<AliasResult | null>(null)
  const [alias, setAlias] = useState('')
  const [target, setTarget] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api.aliases().then((r) => { setData(r); setErr(null) }).catch((e: Error) => setErr(e.message))
  }, [])
  useEffect(load, [load, revision])

  const merge = async (a: string, t: string) => {
    if (!a.trim() || !t.trim() || busy) return
    setBusy(true)
    try {
      setResult(await api.addAlias(a.trim(), t.trim()))
      setErr(null)
      setAlias('')
      setTarget('')
      await refresh()
      load()
    } catch (e) { setErr((e as Error).message) }
    setBusy(false)
  }

  return (
    <div className="scroll-body ent" style={{ flex: 1, overflow: 'auto' }}>
      {err && <div className="note" role="alert">⚠ {err}</div>}
      {result && <MergeResult r={result} />}

      <section className="ent-sec" aria-labelledby="ent-h">
        <h3 id="ent-h" className="mini-h">Entities</h3>
        {data && data.entities.length === 0 && <div className="empty">No entities yet.</div>}
        <ul className="ent-list">
          {data?.entities.map((e) => (
            <li key={e.key}>
              <b>{e.name}</b> <span className="muted">· {e.memories} memor{e.memories === 1 ? 'y' : 'ies'}</span>
              {e.aliases.length > 0 && (
                <span className="ent-aliases"> aka {e.aliases.map((a) => <span className="chip" key={a}>{a}</span>)}</span>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section className="ent-sec" aria-labelledby="auto-h">
        <h3 id="auto-h" className="mini-h">Recent automatic merges</h3>
        {data && data.auto_merges.length === 0 && <div className="hint">None — names were either exact or left alone.</div>}
        <ul className="ent-list">
          {data?.auto_merges.slice().reverse().map((m, i) => (
            <li key={`${m.alias}-${i}`}>
              <span className="chip">{m.alias}</span> → <b>{m.target}</b>{' '}
              <span className="badge b-RESOLVE">{m.auto ? 'automatic' : 'manual'}</span>{' '}
              <span className="muted">{pct(m.score)} · {m.reason}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="ent-sec" aria-labelledby="sug-h">
        <h3 id="sug-h" className="mini-h">Look-alike suggestions</h3>
        {data && data.suggestions.length === 0 && <div className="hint">No look-alike entities.</div>}
        <ul className="ent-list">
          {data?.suggestions.map((s) => (
            <li key={`${s.a}|${s.b}`}>
              <b>{s.b}</b> <span className="muted">may be</span> <b>{s.a}</b>{' '}
              <span className="muted">{pct(s.score)} · {s.reason}</span>{' '}
              <button className="small" disabled={busy} onClick={() => void merge(s.b, s.a)}>Merge</button>
            </li>
          ))}
        </ul>
      </section>

      <section className="ent-sec" aria-labelledby="man-h">
        <h3 id="man-h" className="mini-h">Treat one name as another</h3>
        <form className="row" onSubmit={(e) => { e.preventDefault(); void merge(alias, target) }}>
          <label htmlFor="al-a" className="sr-only">Alias</label>
          <input id="al-a" placeholder="srv-a" value={alias} onChange={(e) => setAlias(e.target.value)} />
          <span className="fixed muted">is another name for</span>
          <label htmlFor="al-t" className="sr-only">Target entity</label>
          <input id="al-t" list="ent-names" placeholder="Server A" value={target} onChange={(e) => setTarget(e.target.value)} />
          <datalist id="ent-names">{data?.entities.map((e) => <option key={e.key} value={e.name} />)}</datalist>
          <button className="small primary" type="submit" disabled={busy || !alias.trim() || !target.trim()}>Merge</button>
        </form>
      </section>

      <FindBox />
    </div>
  )
}
