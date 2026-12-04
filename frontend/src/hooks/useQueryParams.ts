import { useEffect, useRef } from 'react'
import { TAB_IDS, useStore, type TabId } from '../store/useStore'

/**
 * Deep links, applied once after the first snapshot loads:
 *   ?text=…&src=…&date=YYYY-MM-DD&go=1   prefill the composer (and send with go=1)
 *   #timeline | #graph | #table | #review    open a tab
 * The tab is also mirrored back to the hash so views are shareable.
 */
export function useQueryParams(): void {
  const loaded = useStore((s) => s.snap !== null)
  const tab = useStore((s) => s.tab)
  const done = useRef(false)

  useEffect(() => {
    if (!loaded || done.current) return
    done.current = true
    const { setComposer, setTab, send } = useStore.getState()
    const qp = new URLSearchParams(location.search)
    const patch: Record<string, string> = {}
    if (qp.get('text')) patch.text = qp.get('text')!
    if (qp.get('src')) patch.source = qp.get('src')!
    if (qp.get('date')) patch.date = qp.get('date')!
    if (Object.keys(patch).length) setComposer(patch)
    const h = location.hash.slice(1) as TabId
    if (TAB_IDS.includes(h)) setTab(h)
    if (qp.get('go')) void send()
  }, [loaded])

  useEffect(() => {
    if (done.current && location.hash.slice(1) !== tab) history.replaceState(null, '', `#${tab}`)
  }, [tab])
}
