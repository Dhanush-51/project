import { useEffect, useRef } from 'react'

/** Calls `cb(now)` every animation frame while `active`. The callback may change freely between renders. */
export function useAnimationFrame(cb: (now: number) => void, active = true): void {
  const ref = useRef(cb)
  ref.current = cb
  useEffect(() => {
    if (!active) return
    let id = 0
    const loop = (t: number) => {
      ref.current(t)
      id = requestAnimationFrame(loop)
    }
    id = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(id)
  }, [active])
}
