import { EDGE_COLOR, stateColor } from './colors'
import type { Graph } from './graphLayout'
import { stateAt } from './visibility'

export interface DrawOpts {
  selectedId: string | null
  at: number | null
  pulses: Record<string, number>
  now: number
}

interface Theme { text: string; muted: string; panel: string; soft: string; line: string; accent: string }

export function readTheme(): Theme {
  const cs = getComputedStyle(document.documentElement)
  const v = (n: string) => cs.getPropertyValue(n).trim()
  return { text: v('--text'), muted: v('--muted'), panel: v('--panel'), soft: v('--soft'), line: v('--line'), accent: v('--accent') }
}

export const PULSE_MS = 1400
export const hasActivePulse = (p: Record<string, number>, now: number): boolean =>
  Object.values(p).some((t) => now - t < PULSE_MS)

export function drawGraph(canvas: HTMLCanvasElement, g: Graph, o: DrawOpts, th: Theme): void {
  const dpr = window.devicePixelRatio || 1
  const W = canvas.clientWidth, H = canvas.clientHeight
  if (!W || !H) return
  if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
    canvas.width = Math.round(W * dpr)
    canvas.height = Math.round(H * dpr)
  }
  const c = canvas.getContext('2d')
  if (!c) return
  c.setTransform(dpr, 0, 0, dpr, 0, 0)
  c.clearRect(0, 0, W, H)

  for (const e of g.edges) {
    const a = g.nodes.get(e.a), b = g.nodes.get(e.b)
    if (!a || !b) continue
    c.beginPath(); c.moveTo(a.x, a.y); c.lineTo(b.x, b.y)
    if (e.type === 'HAS') { c.strokeStyle = th.line; c.lineWidth = 1; c.setLineDash([]) }
    else { c.strokeStyle = EDGE_COLOR[e.type] ?? '#999'; c.lineWidth = 2; c.setLineDash(e.type === 'CONTRADICTS' ? [5, 4] : []) }
    c.stroke(); c.setLineDash([])
    if (e.type !== 'HAS' && e.type !== 'CONTRADICTS') {
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1, ux = dx / d, uy = dy / d
      const tx = b.x - ux * 46, ty = b.y - uy * 20
      c.fillStyle = c.strokeStyle
      c.beginPath(); c.moveTo(tx, ty)
      c.lineTo(tx - ux * 9 - uy * 5, ty - uy * 9 + ux * 5)
      c.lineTo(tx - ux * 9 + uy * 5, ty - uy * 9 - ux * 5)
      c.fill()
    }
  }

  const ordered = [...g.nodes.values()].sort((a, b) => Number(a.kind === 'ent') - Number(b.kind === 'ent'))
  for (const n of ordered) {
    if (n.kind === 'ent' && n.ent) {
      c.beginPath(); c.arc(n.x, n.y, 26, 0, 7); c.fillStyle = th.accent; c.fill()
      c.fillStyle = '#fff'; c.font = '600 11px system-ui'; c.textAlign = 'center'; c.textBaseline = 'middle'
      const w = n.ent.name.split(' ')
      if (w.length > 1) {
        c.fillText(w.slice(0, -1).join(' ').slice(0, 12), n.x, n.y - 6)
        c.fillText(w[w.length - 1].slice(0, 12), n.x, n.y + 7)
      } else c.fillText(n.ent.name.slice(0, 12), n.x, n.y)
      continue
    }
    const m = n.mem
    if (!m) continue
    const st = stateAt(m, o.at), col = stateColor(st)
    const w = 96, h = 40, x = n.x - w / 2, y = n.y - h / 2
    const dead = st === 'rejected' || st === 'invalidated'
    c.globalAlpha = (st === 'historical' ? 0.6 : st === 'planned' ? 0.4 : 1) * (m.stale ? 0.78 : 1)
    c.fillStyle = th.panel; c.strokeStyle = col; c.lineWidth = o.selectedId === m.id ? 3.5 : 2
    c.setLineDash(dead ? [4, 3] : [])
    c.beginPath(); c.roundRect(x, y, w, h, 8); c.fill(); c.stroke(); c.setLineDash([])
    c.textAlign = 'left'; c.textBaseline = 'alphabetic'
    c.fillStyle = th.muted; c.font = '10px system-ui'
    c.fillText((m.pretty_attribute + (m.context.length ? ` [${m.context.join(',')}]` : '')).slice(0, 19), x + 6, y + 13)
    c.fillStyle = th.text; c.font = '600 12px system-ui'
    const val = m.value.slice(0, 14)
    c.fillText(val, x + 6, y + 27)
    if (dead) {
      c.strokeStyle = col; c.lineWidth = 1.5; c.beginPath()
      c.moveTo(x + 6, y + 23); c.lineTo(x + 6 + Math.min(84, c.measureText(val).width), y + 23); c.stroke()
    }
    if (m.confidence != null) {
      c.fillStyle = th.soft; c.fillRect(x + 6, y + h - 7, w - 12, 3)
      c.fillStyle = col; c.fillRect(x + 6, y + h - 7, (w - 12) * m.confidence, 3)
    }
    if (m.review) { c.font = '13px system-ui'; c.fillStyle = th.text; c.fillText('⚠', x + w - 16, y + 14) }
    c.globalAlpha = 1
    const pt = o.pulses[m.id]
    if (pt !== undefined) {
      const age = (o.now - pt) / PULSE_MS
      if (age >= 0 && age < 1) {
        c.strokeStyle = col; c.lineWidth = 3 * (1 - age); c.globalAlpha = 1 - age
        c.beginPath(); c.roundRect(x - age * 22, y - age * 22, w + age * 44, h + age * 44, 8 + age * 14); c.stroke()
        c.globalAlpha = 1
      }
    }
  }
  if (o.at != null) {
    c.fillStyle = th.accent; c.font = '600 13px system-ui'; c.textAlign = 'left'; c.textBaseline = 'alphabetic'
    c.fillText('⏪ time-travel: world as of ' + new Date(o.at).toISOString().slice(0, 10), 12, 22)
  }
}
