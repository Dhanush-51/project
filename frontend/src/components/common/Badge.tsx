import type { CSSProperties, ReactNode } from 'react'

export function Badge({ kind, children, style }: { kind: string; children?: ReactNode; style?: CSSProperties }) {
  return (
    <span className={`badge b-${kind}`} style={style}>
      {children ?? kind}
    </span>
  )
}

export function ConfBar({ value }: { value: number }) {
  return (
    <div className="row" style={{ margin: '4px 0' }}>
      <div className="bar" role="img" aria-label={`confidence ${value.toFixed(2)}`}>
        <i style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} />
      </div>
      <span className="fixed">{value.toFixed(2)}</span>
    </div>
  )
}
