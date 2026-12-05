import type { Memory, MemState } from '../api/types'
import type { GraphMemory } from './graphTypes'

/** Memories shown in views; "show history & rejected" off hides everything that is not live belief. */
export const isVisible = (m: Pick<GraphMemory, 'state'>, showAll: boolean): boolean =>
  showAll || m.state === 'current' || m.state === 'planned' || m.state === 'disputed'

/** State of a memory as of a time-travel instant (null = live). */
export function stateAt(m: Pick<GraphMemory, 'state' | 'status' | 'valid_from' | 'valid_to'>, at: number | null): MemState {
  if (at == null || m.status === 'rejected' || m.status === 'invalidated') return m.state
  const from = m.valid_from ? Date.parse(m.valid_from) : -Infinity
  const to = m.valid_to ? Date.parse(m.valid_to) : Infinity
  if (at < from) return 'planned'
  if (at >= to) return 'historical'
  return m.status === 'disputed' ? 'disputed' : 'current'
}

/** Range for the graph time-travel slider. */
export function timeBounds(memories: Memory[], now: string): [number, number] {
  const ts = memories.map((m) => Date.parse(m.valid_from ?? m.recorded_at)).filter(Number.isFinite)
  const end = Date.parse(now)
  if (!ts.length) return [end - 864e5 * 30, end]
  return [Math.min(...ts) - 864e5 * 10, end]
}
