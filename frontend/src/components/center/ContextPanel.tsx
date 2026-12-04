import { useEffect, useMemo, useState } from 'react'
import { api } from '../../api/client'
import type { ContextResult } from '../../api/types'
import { useDebounced } from '../../hooks/useDebounced'
import { useStore } from '../../store/useStore'

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    /* fall through to the legacy path */
  }
  const ta = document.createElement('textarea')
  ta.value = text
  ta.setAttribute('readonly', '')
  ta.style.cssText = 'position:fixed;opacity:0;top:0;left:0'
  document.body.appendChild(ta)
  ta.select()
  let ok = false
  try { ok = document.execCommand('copy') } catch { ok = false }
  ta.remove()
  return ok
}

/** LLM-ready memory block for an agent's prompt, within a token budget. Refreshes as memory changes. */
export function ContextPanel() {
  const revision = useStore((s) => s.snap?.n_decisions)
  const now = useStore((s) => s.snap?.now)
  const lastEntity = useStore((s) => s.answer?.subject_name ?? '')
  const [question, setQuestion] = useState('')
  const [entity, setEntity] = useState('')
  const [tokens, setTokens] = useState(400)
  const [data, setData] = useState<ContextResult | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState<'ok' | 'fail' | null>(null)

  const effEntity = entity.trim() || lastEntity
  const req = useMemo(
    () => ({ question: question.trim() || null, entity: effEntity || null, max_tokens: tokens }),
    [question, effEntity, tokens],
  )
  const debounced = useDebounced(req, 250)

  useEffect(() => {
    let live = true
    setBusy(true)
    api.context(debounced)
      .then((r) => { if (live) { setData(r); setErr(null) } })
      .catch((e: Error) => { if (live) setErr(e.message) })
      .finally(() => { if (live) setBusy(false) })
    return () => { live = false }
  }, [debounced, revision, now])

  const ratio = data ? Math.min(1, data.approx_tokens / data.max_tokens) : 0
  const copy = async () => {
    if (!data) return
    setCopied((await copyText(data.text)) ? 'ok' : 'fail')
    setTimeout(() => setCopied(null), 2000)
  }
  const setBudget = (v: number) => setTokens(Math.max(60, Math.min(4000, Math.round(v) || 60)))

  return (
    <div className="scroll-body ctx" style={{ flex: 1, overflow: 'auto' }}>
      <p className="hint">
        What an agent should — and should not — assert, ordered warnings first, within a token budget. Paste it into a system prompt.
      </p>
      <div className="row ctx-form">
        <div>
          <label htmlFor="ctx-q">Question (optional)</label>
          <input id="ctx-q" placeholder="Where is Server A hosted?" value={question} onChange={(e) => setQuestion(e.target.value)} />
        </div>
        <div>
          <label htmlFor="ctx-e">Entity (optional)</label>
          <input id="ctx-e" placeholder={lastEntity ? `${lastEntity} (last asked)` : 'all entities'} value={entity} onChange={(e) => setEntity(e.target.value)} />
        </div>
      </div>
      <div className="row" style={{ marginTop: 8 }}>
        <label htmlFor="ctx-budget" className="fixed muted" style={{ margin: 0 }}>Token budget</label>
        <input id="ctx-budget" type="range" min={60} max={4000} step={20} value={tokens} onChange={(e) => setBudget(+e.target.value)} />
        <input aria-label="Token budget (number)" type="number" min={60} max={4000} value={tokens} onChange={(e) => setBudget(+e.target.value)} style={{ maxWidth: 84, flex: 'none' }} />
        <button className="small primary" onClick={() => void copy()} disabled={!data}>
          {copied === 'ok' ? 'Copied ✓' : copied === 'fail' ? 'Copy failed' : 'Copy'}
        </button>
      </div>
      <div className="meter" role="meter" aria-valuemin={0} aria-valuemax={data?.max_tokens ?? tokens} aria-valuenow={data?.approx_tokens ?? 0} aria-label="Tokens used">
        <div className="bar"><i style={{ width: `${ratio * 100}%`, background: ratio > 0.92 ? 'var(--disp)' : 'var(--accent)' }} /></div>
        <span className="muted">
          ~{data?.approx_tokens ?? 0} / {data?.max_tokens ?? tokens} tokens
          {data && data.omitted > 0 && <> · <span className="warn">{data.omitted} lower-priority line{data.omitted === 1 ? '' : 's'} omitted</span></>}
          {data && data.entities.length > 0 && <> · {data.entities.join(', ')}</>}
        </span>
      </div>
      {err && <div className="note" role="alert">⚠ {err}</div>}
      <pre className="ctx-text" aria-busy={busy} tabIndex={0} aria-label="Context preview">{data?.text ?? 'Loading…'}</pre>
      <span className="sr-only" aria-live="polite">{copied === 'ok' ? 'Copied to clipboard' : ''}</span>
    </div>
  )
}
