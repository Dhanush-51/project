import { useStore } from '../../store/useStore'
import { CounterfactualPanel } from './CounterfactualPanel'

/** "Why do we believe this?" — provenance narrative and what-if analysis for the selected memory. */
export function ExplainPanel() {
  const explain = useStore((s) => s.explain)
  const pick = useStore((s) => s.pick)
  if (!explain) return null
  return (
    <div className="explain" role="region" aria-label="Why we believe this" aria-live="polite">
      <button className="small ghost close" onClick={() => void pick(null)} aria-label="Close explanation">✕</button>
      <h3>WHY WE BELIEVE THIS</h3>
      <ol>
        {explain.narrative.map((l, i) => <li key={i}>{l}</li>)}
      </ol>
      {explain.counterfactual && <CounterfactualPanel cf={explain.counterfactual} />}
    </div>
  )
}
