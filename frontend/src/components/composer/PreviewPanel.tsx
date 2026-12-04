import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import type { PreviewResult } from '../../api/types'
import { splitList } from '../../lib/format'
import { useDebounced } from '../../hooks/useDebounced'
import { useStore } from '../../store/useStore'
import { DecisionItem } from '../common/DecisionItem'

/** Dry run: what memory WOULD decide for the text being typed. Nothing is saved. */
export function PreviewPanel() {
  const composer = useStore((s) => s.composer)
  const revision = useStore((s) => s.snap?.n_decisions)
  const debounced = useDebounced(composer, 280)
  const [result, setResult] = useState<PreviewResult | null>(null)
  const [failed, setFailed] = useState(false)
  const seq = useRef(0)

  useEffect(() => {
    const id = ++seq.current
    if (!debounced.text.trim()) {
      setResult(null)
      setFailed(false)
      return
    }
    api
      .preview({
        text: debounced.text,
        source: debounced.source,
        observed_at: debounced.date || null,
        context: splitList(debounced.ctx),
      })
      .then((r) => {
        if (id === seq.current) { setResult(r); setFailed(false) }
      })
      .catch(() => { if (id === seq.current) setFailed(true) })
  }, [debounced, revision])

  let body
  if (failed) body = <div className="hint">Preview unavailable.</div>
  else if (!result) {
    body = (
      <div className="hint">
        Start typing: before anything is saved, memory shows what it <i>would</i> decide — and how close the call is.
      </div>
    )
  } else if (result.kind === 'ask') body = <div className="note">❓ Looks like a question — press Enter to ask memory.</div>
  else if (result.kind === 'tell') {
    body = (
      <>
        <div className="preview-label">DRY RUN · nothing saved</div>
        {result.decisions.map((d, i) => <DecisionItem key={i} d={d} showMeta={false} />)}
      </>
    )
  }
  return <div className="preview" style={{ marginTop: 10 }} aria-live="polite">{body}</div>
}
