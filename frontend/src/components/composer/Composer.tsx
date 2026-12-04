import { isQuestion } from '../../lib/intent'
import { useStore } from '../../store/useStore'
import { PreviewPanel } from './PreviewPanel'

export function Composer() {
  const c = useStore((s) => s.composer)
  const setComposer = useStore((s) => s.setComposer)
  const send = useStore((s) => s.send)
  const sending = useStore((s) => s.sending)
  const sources = useStore((s) => s.snap?.sources)

  const label = sending ? 'Sending…' : !c.text.trim() ? 'Send' : isQuestion(c.text) ? 'Ask memory ❓' : 'Remember ✍'

  return (
    <section className="card" aria-labelledby="composer-h">
      <h2 id="composer-h">Tell or ask — live preview</h2>
      <label htmlFor="in-text" className="sr-only">Statement or question</label>
      <textarea
        id="in-text"
        value={c.text}
        onChange={(e) => setComposer({ text: e.target.value })}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            void send()
          }
        }}
        placeholder="Tell memory something (Server A migrated to Python 3.12.) or ask (Where does Alice live?)"
      />
      <div className="row">
        <div>
          <label htmlFor="in-src">Source</label>
          <input id="in-src" list="srcs" value={c.source} onChange={(e) => setComposer({ source: e.target.value })} />
          <datalist id="srcs">
            {sources?.map((s) => <option key={s.name} value={s.name} />)}
          </datalist>
        </div>
        <div>
          <label htmlFor="in-date">Observed on</label>
          <input id="in-date" type="date" value={c.date} onChange={(e) => setComposer({ date: e.target.value })} />
        </div>
      </div>
      <label htmlFor="in-ctx">Context (optional, comma separated)</label>
      <input id="in-ctx" placeholder="staging, production" value={c.ctx} onChange={(e) => setComposer({ ctx: e.target.value })} />
      <div style={{ marginTop: 10 }}>
        <button className="primary" onClick={() => void send()} disabled={sending || !c.text.trim()}>{label}</button>{' '}
        <span className="muted" style={{ fontSize: 11.5 }}>Enter to send · Shift+Enter newline</span>
      </div>
      <PreviewPanel />
    </section>
  )
}
