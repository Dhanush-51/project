import type { MemState, MemStatus } from '../api/types'

/** The subset of a memory the graph needs — satisfied by live snapshot memories and by replay memories. */
export interface GraphMemory {
  id: string
  subject: string
  display_subject: string
  pretty_attribute: string
  value: string
  context: string[]
  status: MemStatus
  state: MemState
  valid_from: string | null
  valid_to: string | null
  review: unknown
  stale?: boolean
  confidence?: number
}

export interface GraphEdgeIn {
  type: string
  src: string
  dst: string
}

export interface GraphEntity {
  key: string
  name: string
}
