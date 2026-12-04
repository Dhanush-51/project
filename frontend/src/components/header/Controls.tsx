import { useStore } from '../../store/useStore'

export function TimeControls() {
  const advance = useStore((s) => s.advance)
  const timelapse = useStore((s) => s.timelapse)
  const toggle = useStore((s) => s.toggleTimelapse)
  return (
    <>
      <button onClick={() => void advance(30)} title="move the memory clock forward 30 days">+30 days</button>
      <button
        className={timelapse ? 'live' : ''}
        onClick={toggle}
        aria-pressed={timelapse}
        title="fast-forward the memory clock and watch beliefs go stale"
      >
        {timelapse ? '⏹ Stop time' : '⏩ Time-lapse'}
      </button>
    </>
  )
}

export function ChaosButton() {
  const chaos = useStore((s) => s.chaos)
  return (
    <button onClick={() => void chaos(12)} title="inject random conflicting statements from random sources">
      🎲 Chaos ×12
    </button>
  )
}

export function DemoControls() {
  const demo = useStore((s) => s.snap?.demo)
  const autoplay = useStore((s) => s.autoplay)
  const { toggleAutoplay, demoNext, demoAll, reset } = useStore.getState()
  const finished = !!demo && !demo.next
  return (
    <>
      <button className={autoplay ? 'live' : ''} onClick={toggleAutoplay} aria-pressed={autoplay} disabled={finished && !autoplay}>
        {autoplay ? '⏸ Pause story' : '⏯ Autoplay story'}
      </button>
      <button className="primary" onClick={() => void demoNext()} disabled={finished}>
        {demo?.next ? `▶ Next demo step (${demo.index + 1}/${demo.total})` : 'Demo finished'}
      </button>
      <button onClick={() => void demoAll()} disabled={finished}>Run all</button>
      <button onClick={() => { if (window.confirm('Clear all memory?')) void reset() }}>Reset</button>
    </>
  )
}
