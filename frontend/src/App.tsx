import { useEffect } from 'react'
import { AskPanel } from './components/ask/AskPanel'
import { DecisionLog } from './components/ask/DecisionLog'
import { CenterPanel } from './components/center/CenterPanel'
import { Composer } from './components/composer/Composer'
import { DemoNote } from './components/composer/DemoNote'
import { ErrorBanner } from './components/ErrorBanner'
import { Header } from './components/header/Header'
import { StatsStrip } from './components/header/StatsStrip'
import { SourcesPanel } from './components/sources/SourcesPanel'
import { Toasts } from './components/Toasts'
import { useQueryParams } from './hooks/useQueryParams'
import { useStore } from './store/useStore'

export default function App() {
  const refresh = useStore((s) => s.refresh)
  const ns = useStore((s) => s.ns)
  useEffect(() => { void refresh() }, [refresh])
  useQueryParams()

  return (
    <div className="app">
      <Header />
      <StatsStrip />
      <ErrorBanner />
      <main className="main">
        <div className="col">
          <Composer />
          <DemoNote />
          <SourcesPanel />
        </div>
        <div className="col">
          <CenterPanel key={ns} />
        </div>
        <div className="col">
          <AskPanel />
          <DecisionLog />
        </div>
      </main>
      <Toasts />
    </div>
  )
}
