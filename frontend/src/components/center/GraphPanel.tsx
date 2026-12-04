import { GraphCanvas } from './GraphCanvas'
import { TimeTravel } from './TimeTravel'

export function GraphPanel() {
  return (
    <>
      <GraphCanvas />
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
