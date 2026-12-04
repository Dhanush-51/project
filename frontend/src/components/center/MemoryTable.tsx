import { day } from '../../lib/format'
import { isVisible } from '../../lib/visibility'
import { useStore } from '../../store/useStore'
import { Badge } from '../common/Badge'

export function MemoryTable() {
  const snap = useStore((s) => s.snap)
  const showAll = useStore((s) => s.showAll)
  const selectedId = useStore((s) => s.selectedId)
  const pick = useStore((s) => s.pick)
  if (!snap) return null
  const rows = snap.memories.filter((m) => isVisible(m, showAll))
  if (!rows.length) return <div className="empty">No memories yet.</div>
  return (
    <div className="table-wrap" style={{ flex: 1 }}>
      <table>
        <thead>
          <tr>
            {['id', 'entity', 'attribute', 'value', 'ctx', 'state', 'conf', 'valid', 'sources'].map((h) => <th key={h}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((m) => (
            <tr
              key={m.id}
              className={`row-click${selectedId === m.id ? ' sel' : ''}`}
              tabIndex={0}
              onClick={() => void pick(m.id)}
              onKeyDown={(e) => { if (e.key === 'Enter') void pick(m.id) }}
            >
              <td>{m.id}</td>
              <td>{m.display_subject}</td>
              <td>{m.pretty_attribute}</td>
              <td><b>{m.value}</b></td>
              <td>{m.context.join(', ')}</td>
              <td>
                <Badge kind={m.state} />
                {m.stale && <span title="stale"> 🕒</span>}
                {m.review && <span className="warn" title="premise changed"> ⚠</span>}
              </td>
              <td style={{ minWidth: 70 }}>
                <div className="bar"><i style={{ width: `${m.confidence * 100}%` }} /></div>
                {m.confidence.toFixed(2)}
              </td>
              <td className="muted">{day(m.valid_from, '…')} → {day(m.valid_to, 'now')}</td>
              <td className="muted">{[...new Set(m.evidence.filter((e) => e.kind === 'assert').map((e) => e.source))].join(', ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
