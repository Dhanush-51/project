import { useMemo } from 'react'
import { quickQuestions } from '../../lib/quick'
import { trunc } from '../../lib/format'
import { useStore } from '../../store/useStore'
import { AnswerCard } from './AnswerCard'

export function AskPanel() {
  const form = useStore((s) => s.askForm)
  const setAskForm = useStore((s) => s.setAskForm)
  const ask = useStore((s) => s.ask)
  const asking = useStore((s) => s.asking)
  const answer = useStore((s) => s.answer)
  const snap = useStore((s) => s.snap)
  const quick = useMemo(() => (snap ? quickQuestions(snap) : []), [snap])

  return (
    <section className="card" aria-labelledby="ask-h">
      <h2 id="ask-h">Ask memory</h2>
      <label htmlFor="q" className="sr-only">Question</label>
      <input
        id="q"
        placeholder="What Python version does Server A use?"
        value={form.q}
        onChange={(e) => setAskForm({ q: e.target.value })}
        onKeyDown={(e) => { if (e.key === 'Enter') void ask() }}
      />
      <div className="row" style={{ marginTop: 6 }}>
        <input aria-label="Context" placeholder="context (e.g. staging)" value={form.ctx} onChange={(e) => setAskForm({ ctx: e.target.value })} />
        <input aria-label="As of date" type="date" title="as of date" value={form.asof} onChange={(e) => setAskForm({ asof: e.target.value })} />
        <button className="primary" onClick={() => void ask()} disabled={asking || !form.q.trim()}>{asking ? '…' : 'Ask'}</button>
      </div>
      <div className="quick" aria-label="Suggested questions">
        {quick.map((q) => (
          <button key={q} className="small" title={q} onClick={() => void ask(q)}>{trunc(q, 40)}</button>
        ))}
      </div>
      <div style={{ marginTop: 10 }} aria-live="polite" aria-busy={asking}>
        {asking && !answer ? <div className="skeleton" /> : answer ? <AnswerCard a={answer} /> : (
          <div className="empty">Ask in plain English — answers carry confidence, history and caveats. Try “Tell me about …”.</div>
        )}
      </div>
    </section>
  )
}
