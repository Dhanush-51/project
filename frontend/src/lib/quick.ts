import type { Snapshot } from '../api/types'

/** Context-aware starter questions generated from what memory currently holds. */
export function quickQuestions(snap: Snapshot, limit = 9): string[] {
  const seen = new Set<string>()
  const qs: string[] = []
  for (const m of [...snap.memories].reverse()) {
    if (m.status === 'rejected' || m.status === 'invalidated') continue
    const key = `${m.subject}|${m.attribute}`
    if (seen.has(key)) continue
    seen.add(key)
    const n = m.display_subject
    let q: string | null = null
    if (m.attribute.endsWith('_version')) q = `What ${m.pretty_attribute.replace(' version', '')} version does ${n} use?`
    else if (m.attribute === 'location') q = `Where is ${n}?`
    else if (m.attribute === 'memory') q = `How much memory does ${n} have?`
    else if (m.attribute === 'status') q = `What is the status of ${n}?`
    else if (m.attribute === 'owner') q = `Who owns ${n}?`
    else if (m.attribute === 'employer') q = `Where does ${n} work?`
    if (q) qs.push(q)
  }
  const first = snap.memories.find((m) => m.attribute.endsWith('_version') && m.valid_from)
  if (first && first.valid_from) {
    qs.push(`What ${first.pretty_attribute.replace(' version', '')} version did ${first.display_subject} use in ${first.valid_from.slice(0, 7)}?`)
  }
  const counts: Record<string, number> = {}
  snap.memories.forEach((m) => { counts[m.display_subject] = (counts[m.display_subject] ?? 0) + 1 })
  const top = Object.entries(counts).sort((a, b) => b[1] - a[1])[0]
  const dates = snap.memories.map((m) => m.valid_from).filter((d): d is string => !!d).sort()
  const extra: string[] = []
  if (top) extra.push(`Tell me about ${top[0]}`)
  if (dates.length) extra.push(`What changed since ${dates[Math.floor(dates.length / 2)].slice(0, 10)}?`)
  return [...extra, ...qs].slice(0, limit)
}
