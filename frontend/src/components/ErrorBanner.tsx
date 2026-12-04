import { useStore } from '../store/useStore'

export function ErrorBanner() {
  const error = useStore((s) => s.error)
  const dismiss = useStore((s) => s.dismissError)
  const refresh = useStore((s) => s.refresh)
  if (!error) return null
  return (
    <div className="error-banner" role="alert">
      <span>⚠ {error}</span>
      <span className="grow" />
      <button className="small" onClick={() => void refresh()}>Retry</button>
      <button className="small ghost" onClick={dismiss} aria-label="Dismiss error">✕</button>
    </div>
  )
}
