import type { Action, MemState } from '../api/types'

// Hex values are needed for canvas / SVG attributes; CSS badges use the same palette via tokens.css.
export const STATE_COLOR: Record<MemState, string> = {
  current: '#2e9e5b',
  historical: '#8a93a0',
  disputed: '#d99a00',
  rejected: '#d64545',
  invalidated: '#d64545',
  planned: '#3b82f6',
}

export const ACTION_COLOR: Record<Action, string> = {
  NEW: '#2e9e5b', REINFORCE: '#2e9e5b', REPLACE: '#d97706', MODIFY: '#8b5cf6', COEXIST: '#3b82f6',
  REJECT: '#d64545', DISPUTE: '#d99a00', RESOLVE: '#0f9d8a', RETRACT: '#d64545', BACKFILL: '#8a93a0',
  FLAG: '#c026d3', NOOP: '#9aa3b2', UNPARSED: '#9aa3b2',
}

export const EDGE_COLOR: Record<string, string> = {
  SUPERSEDES: '#2e9e5b', REFINES: '#8b5cf6', CONTRADICTS: '#d64545', DEPENDS_ON: '#3b82f6',
}

export const stateColor = (s: string): string => STATE_COLOR[s as MemState] ?? '#999'
export const actionColor = (a: string): string => ACTION_COLOR[a as Action] ?? '#999'
