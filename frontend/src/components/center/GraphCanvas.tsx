import { useEffect, useMemo, useRef } from 'react'
import { drawGraph, hasActivePulse, readTheme } from '../../lib/drawGraph'
import { buildGraph, emptyGraph, hitTest, simulate, type GNode, type Graph } from '../../lib/graphLayout'
import { isVisible } from '../../lib/visibility'
import { useAnimationFrame } from '../../hooks/useAnimationFrame'
import { useElementSize } from '../../hooks/useElementSize'
import { useStore } from '../../store/useStore'

// Layout survives tab switches (the component unmounts) so nodes do not jump around.
let cached: Graph = emptyGraph()

export function GraphCanvas() {
  const snap = useStore((s) => s.snap)
  const showAll = useStore((s) => s.showAll)
  const selectedId = useStore((s) => s.selectedId)
  const scrubAt = useStore((s) => s.scrubAt)
  const pick = useStore((s) => s.pick)

  const [wrapRef, size] = useElementSize<HTMLDivElement>()
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const dirty = useRef(true)
  const simLeft = useRef({ left: 0, total: 1 })
  const drag = useRef<{ node: GNode; moved: boolean; x0: number; y0: number } | null>(null)

  const memories = useMemo(() => (snap ? snap.memories.filter((m) => isVisible(m, showAll)) : []), [snap, showAll])

  // (Re)build the layout when the visible memories change or the canvas is first measured.
  useEffect(() => {
    if (!snap || !size.width || !size.height) return
    const r = buildGraph(snap.entities, memories, snap.edges, cached, size.width, size.height)
    cached = r.graph
    dirty.current = true
    if (r.same) return
    if (!r.hadNodes) {
      for (let k = 450; k > 0; k--) simulate(cached, k / 450, size.width, size.height)
    } else simLeft.current = { left: 90, total: 90 }
  }, [snap, memories, size.width, size.height])

  useEffect(() => { dirty.current = true }, [selectedId, scrubAt])
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const on = () => { dirty.current = true }
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])

  useAnimationFrame(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const sim = simLeft.current
    if (sim.left > 0) {
      simulate(cached, 0.25 + (0.6 * sim.left) / sim.total, canvas.clientWidth, canvas.clientHeight)
      sim.left--
      dirty.current = true
    }
    const now = performance.now()
    const pulses = useStore.getState().pulse
    const active = hasActivePulse(pulses, now)
    if (dirty.current || active) {
      drawGraph(canvas, cached, { selectedId, at: scrubAt, pulses, now }, readTheme())
      dirty.current = active
    }
  })

  const local = (e: React.PointerEvent) => {
    const r = e.currentTarget.getBoundingClientRect()
    return { x: e.clientX - r.left, y: e.clientY - r.top }
  }
  const onDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { x, y } = local(e)
    const node = hitTest(cached, x, y)
    if (node) {
      drag.current = { node, moved: false, x0: x, y0: y }
      e.currentTarget.setPointerCapture(e.pointerId)
    }
  }
  const onMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { x, y } = local(e)
    const d = drag.current
    if (d) {
      if (Math.hypot(x - d.x0, y - d.y0) > 4) d.moved = true
      if (d.moved) { d.node.x = x; d.node.y = y; dirty.current = true }
    } else e.currentTarget.style.cursor = hitTest(cached, x, y) ? 'pointer' : 'default'
  }
  const onUp = () => {
    const d = drag.current
    drag.current = null
    if (d && !d.moved && d.node.kind === 'mem') void pick(d.node.id)
  }

  return (
    <div className="graph-wrap" ref={wrapRef}>
      <canvas
        ref={canvasRef}
        role="img"
        aria-label="Memory graph: entities and their beliefs. The All memories tab lists the same data as a table."
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
      />
      {memories.length === 0 && (
        <div className="empty-graph">
          <div>
            <div style={{ fontSize: 28 }}>🕸</div>
            <b>Memory is empty</b>
            <div>Tell memory something, or press “Next demo step” to watch beliefs form and change.</div>
          </div>
        </div>
      )}
    </div>
  )
}
