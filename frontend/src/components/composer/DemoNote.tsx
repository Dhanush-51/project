import { useStore } from '../../store/useStore'

export function DemoNote() {
  const note = useStore((s) => s.note)
  if (!note) return null
  return (
    <section className="card" aria-live="polite">
      <h2>Demo narration</h2>
      <div style={{ fontWeight: 600 }}>{note.title}</div>
      <div className="muted" style={{ marginTop: 4 }}>{note.text}</div>
    </section>
  )
}
