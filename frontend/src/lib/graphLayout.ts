import type { GraphEdgeIn, GraphEntity, GraphMemory } from './graphTypes'

export interface GNode {
  id: string
  kind: 'ent' | 'mem'
  ent?: GraphEntity
  mem?: GraphMemory
  x: number
  y: number
  vx: number
  vy: number
}

export interface GEdge {
  a: string
  b: string
  type: string
  len: number
}

export interface Graph {
  nodes: Map<string, GNode>
  edges: GEdge[]
}

export const emptyGraph = (): Graph => ({ nodes: new Map(), edges: [] })

/** Build nodes/edges for the visible memories, preserving positions of nodes that already existed. */
export function buildGraph(entities: GraphEntity[], memories: GraphMemory[], edges: GraphEdgeIn[], old: Graph, W: number, H: number) {
  const ids = new Set(memories.map((m) => m.id))
  const ents = new Set(memories.map((m) => m.subject))
  const nodes = new Map<string, GNode>()
  const place = (n: Omit<GNode, 'x' | 'y' | 'vx' | 'vy'>, x: number, y: number) => {
    const o = old.nodes.get(n.id)
    nodes.set(n.id, { ...n, x: o ? o.x : x, y: o ? o.y : y, vx: 0, vy: 0 })
  }
  let i = 0
  for (const e of entities) {
    if (!ents.has(e.key)) continue
    const a = (2 * Math.PI * i++) / Math.max(1, ents.size)
    place({ id: 'e:' + e.key, kind: 'ent', ent: e }, W / 2 + Math.cos(a) * W * 0.28, H / 2 + Math.sin(a) * H * 0.28)
  }
  for (const m of memories) {
    const p = nodes.get('e:' + m.subject) ?? { x: W / 2, y: H / 2 }
    place({ id: m.id, kind: 'mem', mem: m }, p.x + (Math.random() - 0.5) * 120, p.y + (Math.random() - 0.5) * 120)
  }
  const gedges: GEdge[] = memories.map((m) => ({ a: 'e:' + m.subject, b: m.id, type: 'HAS', len: 150 }))
  for (const e of edges) if (ids.has(e.src) && ids.has(e.dst)) gedges.push({ a: e.src, b: e.dst, type: e.type, len: 170 })
  const same = old.nodes.size === nodes.size && [...nodes.keys()].every((k) => old.nodes.has(k))
  return { graph: { nodes, edges: gedges } as Graph, same, hadNodes: old.nodes.size > 0 }
}

/** One step of the force simulation (repulsion + springs + gravity), clamped inside the viewport. */
export function simulate(g: Graph, heat: number, W: number, H: number): void {
  const N = [...g.nodes.values()]
  for (let i = 0; i < N.length; i++) {
    for (let j = i + 1; j < N.length; j++) {
      const a = N[i], b = N[j]
      let dx = a.x - b.x, dy = a.y - b.y
      const d2 = dx * dx + dy * dy + 0.01
      if (d2 > 160000) continue
      const f = (a.kind === 'ent' || b.kind === 'ent' ? 9000 : 7000) / d2
      const d = Math.sqrt(d2)
      dx /= d; dy /= d
      a.vx += dx * f; a.vy += dy * f
      b.vx -= dx * f; b.vy -= dy * f
    }
  }
  for (const e of g.edges) {
    const a = g.nodes.get(e.a), b = g.nodes.get(e.b)
    if (!a || !b) continue
    let dx = b.x - a.x, dy = b.y - a.y
    const d = Math.sqrt(dx * dx + dy * dy) + 0.01
    const f = (d - e.len) * 0.02
    dx /= d; dy /= d
    a.vx += dx * f; a.vy += dy * f
    b.vx -= dx * f; b.vy -= dy * f
  }
  const h = Math.max(0.15, heat)
  for (const n of N) {
    n.vx += (W / 2 - n.x) * 0.0025
    n.vy += (H / 2 - n.y) * 0.0025
    n.x += Math.max(-12, Math.min(12, n.vx)) * h
    n.y += Math.max(-12, Math.min(12, n.vy)) * h
    n.vx *= 0.6; n.vy *= 0.6
    n.x = Math.max(70, Math.min(W - 70, n.x))
    n.y = Math.max(30, Math.min(H - 30, n.y))
  }
}

export function hitTest(g: Graph, x: number, y: number): GNode | null {
  const list = [...g.nodes.values()].reverse()
  for (const n of list) {
    if (n.kind === 'mem' && Math.abs(x - n.x) < 48 && Math.abs(y - n.y) < 20) return n
    if (n.kind === 'ent' && Math.hypot(x - n.x, y - n.y) < 26) return n
  }
  return null
}
