import type { Answer, Change, Fact } from '../../api/types'
import { ctxLabel, day } from '../../lib/format'
import { useStore } from '../../store/useStore'
import { Badge } from '../common/Badge'
import { ProbabilityBadge, ProbBar } from '../common/Probability'

const QUIET = ['history', 'rejected', 'other_contexts', 'none', 'interpreted', 'unknown_attribute']

/** "Interpreted your description as Server A (similarity 0.62); …" -> "Interpreted as Server A (0.62)" */
function interpretedLabel(text: string): string {
  const m = /as (.+?) \(similarity ([\d.]+)\)/.exec(text)
  return m ? `Interpreted as ${m[1]} (${m[2]})` : text
}

function FactList({ a }: { a: Answer }) {
  const pick = useStore((s) => s.pick)
  return (
    <>
      {a.facts.map((x: Fact) => (
        <div className="fact" key={x.id}>
          {a.kind === 'profile' && (
            <div className="muted">{x.pretty_attribute}{ctxLabel(x.context)}</div>
          )}
          <b>{x.value}</b> <Badge kind={x.state} />{' '}
          {x.stale && <Badge kind="stale" style={{ background: '#999' }} />}
          {x.review && <span className="warn"> ⚠ needs review</span>}
          <button className="small why" onClick={() => void pick(x.id)}>why?</button>
          <ProbBar p={x.probability ?? x.confidence} raw={x.confidence} />
          {x.sources.map((s, i) => (
            <span className="chip" key={i} title={s.text}>{s.name} · trust {s.trust} · {day(s.observed_at)}</span>
          ))}
        </div>
      ))}
    </>
  )
}

function ChangeList({ changes }: { changes: Change[] }) {
  const pick = useStore((s) => s.pick)
  if (!changes.length) return <div className="empty">Nothing changed in that window.</div>
  return (
    <>
      {changes.map((c, i) => (
        <div className="fact" key={`${c.id}-${i}`}>
          <Badge kind={c.kind} /> <b>{c.subject}</b> · {c.pretty_attribute}{ctxLabel(c.context)}
          <button className="small why" onClick={() => void pick(c.id)}>why?</button>
          <div style={{ marginTop: 3 }}>
            {c.kind === 'changed' && <>{c.from} → <b>{c.to}</b></>}
            {c.kind === 'new' && <b>{c.to}</b>}
            {c.kind === 'ended' && <s>{c.from}</s>}{' '}
            <span className="muted">{day(c.at)} · {c.source}</span>
          </div>
        </div>
      ))}
    </>
  )
}

function History({ a }: { a: Answer }) {
  if (a.kind !== 'fact' || a.history.length <= 1) return null
  return (
    <div className="note">
      <b>History</b>
      {a.history.map((h) => (
        <div key={h.id}>
          <Badge kind={h.state} /> {h.value}{' '}
          <span className="muted">{day(h.valid_from, '?')} → {day(h.valid_to, 'now')}</span>
        </div>
      ))}
    </div>
  )
}

export function AnswerCard({ a }: { a: Answer }) {
  const caveats = (a.caveats ?? []).filter((c) => !QUIET.includes(c.kind))
  const interpreted = (a.caveats ?? []).filter((c) => c.kind === 'interpreted')
  const unknown = (a.caveats ?? []).filter((c) => c.kind === 'unknown_attribute')
  const extra = a.kind === 'fact' ? a.answer.slice((a.summary ?? '').length).trim() : ''
  return (
    <div>
      <div className="answer">
        <Badge kind="kind">{a.kind}</Badge> <b>{a.summary || a.answer}</b>
        {a.probability != null && (
          <> <ProbabilityBadge p={a.probability} raw={a.confidence} label={a.confidence_label} /></>
        )}
        {a.probability != null && a.confidence != null && (
          <div className="muted raw-conf">raw evidence confidence {a.confidence.toFixed(2)} ({a.confidence_label}) · calibrated on simulated streams, not guaranteed on your data</div>
        )}
        {interpreted.length > 0 && (
          <div style={{ marginTop: 5 }}>
            {interpreted.map((c, i) => (
              <span key={i} className="chip info" title={c.text}><span aria-hidden="true">ℹ</span> {interpretedLabel(c.text)}</span>
            ))}
          </div>
        )}
        {extra && <div className="muted" style={{ marginTop: 5, fontSize: 12.5 }}>{extra}</div>}
        {unknown.map((c, i) => (
          <div key={i} className="muted unknown-note"><span aria-hidden="true">∅</span> {c.text}</div>
        ))}
        {caveats.length > 0 && (
          <div style={{ marginTop: 5 }}>
            {caveats.map((c, i) => (
              <span key={i} className={`chip ${c.kind === 'conflict' ? 'conflict' : 'alert'}`}>⚠ {c.text}</span>
            ))}
          </div>
        )}
      </div>
      {a.kind === 'diff' ? <ChangeList changes={a.changes ?? []} /> : <FactList a={a} />}
      <History a={a} />
    </div>
  )
}
