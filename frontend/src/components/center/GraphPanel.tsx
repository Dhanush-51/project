import { useCallback } from 'react'
import { useStore } from '../../store/useStore'
import { GraphCanvas } from './GraphCanvas'
import { TimeTravel } from './TimeTravel'

const EMPTY: never[] = []

export function GraphPanel() {
  const snap = useStore((s) => s.snap)
  const ns = useStore((s) => s.ns)
  const showAll = useStore((s) => s.showAll)
  const selectedId = useStore((s) => s.selectedId)
  const scrubAt = useStore((s) => s.scrubAt)
  const pick = useStore((s) => s.pick)
  const pulses = useCallback(() => useStore.getState().pulse, [])
  return (
    <>
      <GraphCanvas
        cacheKey={`live:${ns}`}
        entities={snap?.entities ?? EMPTY}
        memories={snap?.memories ?? EMPTY}
        edges={snap?.edges ?? EMPTY}
        showAll={showAll}
        scrubAt={scrubAt}
        selectedId={selectedId}
        pulses={pulses}
        onPick={(id) => void pick(id)}
      />
      <div className="legend">
        <span><i style={{ borderColor: 'var(--cur)' }} />current</span>
        <span><i style={{ borderColor: 'var(--hist)' }} />historical</span>
        <span><i style={{ borderColor: 'var(--disp)' }} />disputed</span>
        <span><i className="dashed" style={{ borderColor: 'var(--rej)' }} />rejected / wrong</span>
        <span><i style={{ borderColor: 'var(--plan)' }} />planned</span>
        <span>
          edges: <b style={{ color: 'var(--cur)' }}>supersedes</b> · <b style={{ color: 'var(--purple)' }}>refines</b> ·{' '}
          <b style={{ color: 'var(--rej)' }}>contradicts</b> · <b style={{ color: 'var(--plan)' }}>depends on</b>
        </span>
        <span>click a node to see why we believe it · drag to rearrange</span>
      </div>
      <TimeTravel />
    </>
  )
}
