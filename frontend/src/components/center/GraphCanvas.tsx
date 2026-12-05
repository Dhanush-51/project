import { useEffect, useMemo, useRef } from 'react'
import { drawGraph, hasActivePulse, readTheme } from '../../lib/drawGraph'
import { buildGraph, emptyGraph, hitTest, simulate, type GNode, type Graph } from '../../lib/graphLayout'
import type { GraphEdgeIn, GraphEntity, GraphMemory } from '../../lib/graphTypes'
import { isVisible } from '../../lib/visibility'
import { useAnimationFrame } from '../../hooks/useAnimationFrame'
import { useElementSize } from '../../hooks/useElementSize'

// Layouts survive tab switches (components unmount) so nodes do not jump around. One layout per `cacheKey`.
const layouts = new Map<string, Graph>()

export interface GraphCanvasProps {
  cacheKey: string
  entities: GraphEntity[]
  memories: GraphMemory[]
  edges: GraphEdgeIn[]
  showAll?: boolean
  scrubAt?: number | null
  selectedId?: string | null
  /** Read every frame: memory id -> performance.now() when it last changed (drives the pulse ring). */
  pulses: () => Record<string, number>
  onPick?: (id: string) => void
  emptyText?: string
}

export function GraphCanvas({
  cacheKey, entities, memories: all, edges, showAll = true, scrubAt = null, selectedId = null, pulses, onPick, emptyText,
}: GraphCanvasProps) {
  const [wrapRef, size] = useElementSize<HTMLDivElement>()
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const dirty = useRef(true)
  const simLeft = useRef({ left: 0, total: 1 })
  const drag = useRef<{ node: GNode; moved: boolean; x0: number; y0: number } | null>(null)

  const memories = useMemo(() => all.filter((m) => isVisible(m, showAll)), [all, showAll])

  // (Re)build the layout when the visible memories change or the canvas is first measured.
  useEffect(() => {
    if (!size.width || !size.height) return
    const old = layouts.get(cacheKey) ?? emptyGraph()
    const r = buildGraph(entities, memories, edges, old, size.width, size.height)
    layouts.set(cacheKey, r.graph)
    dirty.current = true
    if (r.same) return
    if (!r.hadNodes) {
      for (let k = 450; k > 0; k--) simulate(r.graph, k / 450, size.width, size.height)
    } else simLeft.current = { left: 90, total: 90 }
  }, [cacheKey, entities, memories, edges, size.width, size.height])

  useEffect(() => { dirty.current = true }, [selectedId, scrubAt])
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const on = () => { dirty.current = true }
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])

  useAnimationFrame(() => {
    const canvas = canvasRef.current
    const g = layouts.get(cacheKey)
    if (!canvas || !g) return
    const sim = simLeft.current
    if (sim.left > 0) {
      simulate(g, 0.25 + (0.6 * sim.left) / sim.total, canvas.clientWidth, canvas.clientHeight)
      sim.left--
      dirty.current = true
    }
    const now = performance.now()
    const p = pulses()
    const active = hasActivePulse(p, now)
    if (dirty.current || active) {
      drawGraph(canvas, g, { selectedId, at: scrubAt, pulses: p, now }, readTheme())
      dirty.current = active
    }
  })

  const local = (e: React.PointerEvent) => {
    const r = e.currentTarget.getBoundingClientRect()
    return { x: e.clientX - r.left, y: e.clientY - r.top }
  }
  const graph = () => layouts.get(cacheKey) ?? emptyGraph()
  const onDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { x, y } = local(e)
    const node = hitTest(graph(), x, y)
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
    } else e.currentTarget.style.cursor = hitTest(graph(), x, y) ? 'pointer' : 'default'
  }
  const onUp = () => {
    const d = drag.current
    drag.current = null
    if (d && !d.moved && d.node.kind === 'mem') onPick?.(d.node.id)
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
            <div>{emptyText ?? 'Tell memory something, or press “Next demo step” to watch beliefs form and change.'}</div>
          </div>
        </div>
      )}
    </div>
  )
}
