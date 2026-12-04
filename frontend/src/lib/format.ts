import type { Memory } from '../api/types'

export const day = (s: string | null | undefined, fallback = ''): string => (s ? s.slice(0, 10) : fallback)

export const signed = (v: number): string => (v >= 0 ? '+' : '') + v.toFixed(2)

export const ctxLabel = (ctx: string[]): string => (ctx.length ? ` [${ctx.join(', ')}]` : '')

export const laneOf = (m: Memory): string => m.pretty_attribute + (m.context.length ? ` [${m.context.join(',')}]` : '')

export const splitList = (s: string): string[] => s.split(',').map((x) => x.trim()).filter(Boolean)

export const trunc = (s: string, n: number): string => (s.length > n ? s.slice(0, n - 1) + '…' : s)

export const isoDay = (ms: number): string => new Date(ms).toISOString().slice(0, 10)

export const trustColor = (t: number): string => (t < 0.5 ? 'var(--rej)' : t < 0.75 ? 'var(--disp)' : 'var(--cur)')
