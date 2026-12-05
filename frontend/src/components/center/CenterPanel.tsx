import { useRef } from 'react'
import { TAB_IDS, useStore, type TabId } from '../../store/useStore'
import { CalibrationPanel } from './CalibrationPanel'
import { ComparePanel } from './ComparePanel'
import { ContextPanel } from './ContextPanel'
import { EntitiesPanel } from './EntitiesPanel'
import { ExplainPanel } from './ExplainPanel'
import { GraphPanel } from './GraphPanel'
import { MemoryTable } from './MemoryTable'
import { ReplayPanel } from './ReplayPanel'
import { ReviewQueue } from './ReviewQueue'
import { TimelinePanel } from './TimelinePanel'

const LABEL: Record<TabId, string> = {
  graph: 'Memory graph',
  timeline: 'Timeline · time travel',
  table: 'All memories',
  review: 'Review queue',
  compare: 'vs naive memory',
  replay: 'Replay',
  entities: 'Entities',
  context: 'Agent context',
  calibration: 'Calibration',
}

export function CenterPanel() {
  const tab = useStore((s) => s.tab)
  const setTab = useStore((s) => s.setTab)
  const showAll = useStore((s) => s.showAll)
  const setShowAll = useStore((s) => s.setShowAll)
  const reviewCount = useStore((s) => s.snap?.review.length ?? 0)
  const refs = useRef<Record<string, HTMLButtonElement | null>>({})

  const onKey = (e: React.KeyboardEvent) => {
    const i = TAB_IDS.indexOf(tab)
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    const next = TAB_IDS[(i + (e.key === 'ArrowRight' ? 1 : TAB_IDS.length - 1)) % TAB_IDS.length]
    setTab(next)
    refs.current[next]?.focus()
  }

  return (
    <section className="card grow-card" aria-label="Memory views">
      <div className="tabs" role="tablist" onKeyDown={onKey}>
        {TAB_IDS.map((t) => (
          <button
            key={t}
            ref={(el) => { refs.current[t] = el }}
            role="tab"
            id={`tab-${t}`}
            aria-selected={tab === t}
            aria-controls={`panel-${t}`}
            tabIndex={tab === t ? 0 : -1}
            className="tab"
            onClick={() => setTab(t)}
          >
            {LABEL[t]}
            {t === 'review' && reviewCount > 0 && <> <span className="badge b-FLAG">{reviewCount}</span></>}
          </button>
        ))}
        <span className="grow" />
        {(tab === 'graph' || tab === 'timeline' || tab === 'table') && (
          <label style={{ margin: 0, display: 'flex', gap: 5, alignItems: 'center' }}>
            <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} /> show history &amp; rejected
          </label>
        )}
      </div>
      <div className="tab-panel" role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === 'graph' && <GraphPanel />}
        {tab === 'timeline' && <TimelinePanel />}
        {tab === 'table' && <MemoryTable />}
        {tab === 'review' && <ReviewQueue />}
        {tab === 'compare' && <ComparePanel />}
        {tab === 'replay' && <ReplayPanel />}
        {tab === 'entities' && <EntitiesPanel />}
        {tab === 'context' && <ContextPanel />}
        {tab === 'calibration' && <CalibrationPanel />}
      </div>
      <ExplainPanel />
    </section>
  )
}
