import { useEffect, useState } from 'react'
import { DEFAULT_NS, NS_PATTERN } from '../../api/client'
import { useStore } from '../../store/useStore'

/** Memory is isolated per namespace (user / agent / project). The active one is always badged. */
export function NamespaceSwitcher() {
  const ns = useStore((s) => s.ns)
  const list = useStore((s) => s.namespaces)
  const liveCount = useStore((s) => s.snap?.memories.length)
  const setNs = useStore((s) => s.setNs)
  const load = useStore((s) => s.loadNamespaces)
  const create = useStore((s) => s.createNamespace)
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => { void load() }, [load])

  const names = [...new Set([DEFAULT_NS, ...list.map((n) => n.name), ns])]
  const info = (n: string) => list.find((x) => x.name === n)
  const valid = name === '' || NS_PATTERN.test(name)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    const msg = await create(name)
    if (msg) setErr(msg)
    else { setAdding(false); setName(''); setErr(null) }
  }

  return (
    <div className="ns" role="group" aria-label="Memory namespace">
      <span className={`ns-badge${ns === DEFAULT_NS ? '' : ' custom'}`} title="Everything you see and change belongs to this namespace only">
        🗂 {ns}
      </span>
      <label htmlFor="ns-select" className="sr-only">Switch namespace</label>
      <select id="ns-select" value={ns} onChange={(e) => void setNs(e.target.value)} onFocus={() => void load()}>
        {names.map((n) => {
          const count = n === ns && liveCount != null ? liveCount : info(n)?.memories
          return <option key={n} value={n}>{n}{count != null ? ` · ${count} memories` : ''}</option>
        })}
      </select>
      {adding ? (
        <form className="ns-form" onSubmit={(e) => void submit(e)}>
          <label htmlFor="ns-new" className="sr-only">New namespace name</label>
          <input
            id="ns-new" autoFocus placeholder="user:alice" value={name} aria-invalid={!valid} aria-describedby="ns-err"
            onChange={(e) => { setName(e.target.value); setErr(null) }}
            onKeyDown={(e) => { if (e.key === 'Escape') { setAdding(false); setErr(null) } }}
          />
          <button className="small primary" type="submit" disabled={!name.trim() || !valid}>Create</button>
          <button className="small ghost" type="button" onClick={() => { setAdding(false); setName(''); setErr(null) }} aria-label="Cancel">✕</button>
          <span id="ns-err" className="ns-err" role="alert">
            {!valid ? 'Letters, digits and . _ : @ - only; start with a letter or digit; max 64.' : err}
          </span>
        </form>
      ) : (
        <button className="small" onClick={() => setAdding(true)}>+ New</button>
      )}
    </div>
  )
}
