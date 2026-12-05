import { day } from '../../lib/format'
import { useStore } from '../../store/useStore'
import { NamespaceSwitcher } from './NamespaceSwitcher'
import { ChaosButton, DemoControls, TimeControls } from './Controls'

export function Header() {
  const now = useStore((s) => s.snap?.now)
  return (
    <header className="header">
      <h1 className="brand">
        Memory<span>Mesh</span>
      </h1>
      <span className="tagline">conflict-aware, bitemporal, provenance-tracked long-term memory</span>
      <NamespaceSwitcher />
      <span className="grow" />
      <span className="tagline clock">
        memory clock: <b>{now ? day(now) : '—'}</b>
      </span>
      <div className="header-actions">
        <TimeControls />
        <ChaosButton />
        <DemoControls />
      </div>
    </header>
  )
}
