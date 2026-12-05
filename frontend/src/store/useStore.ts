import { create } from 'zustand'
import { api, ApiError, DEFAULT_NS, NS_PATTERN, setClientNamespace } from '../api/client'
import type { Action, Answer, Decision, Explain, NamespaceInfo, Snapshot } from '../api/types'
import { splitList } from '../lib/format'

export type TabId =
  | 'graph' | 'timeline' | 'table' | 'review' | 'compare' | 'replay' | 'entities' | 'context' | 'calibration'
export const TAB_IDS: TabId[] = [
  'graph', 'timeline', 'table', 'review', 'compare', 'replay', 'entities', 'context', 'calibration',
]

const NS_KEY = 'mm.ns'
/** Active namespace at startup: ?ns= beats localStorage beats "default". */
function initialNamespace(): string {
  let ns: string | null = null
  try { ns = new URLSearchParams(location.search).get('ns') } catch { /* no window */ }
  if (!ns) { try { ns = localStorage.getItem(NS_KEY) } catch { /* storage blocked */ } }
  return ns && NS_PATTERN.test(ns) ? ns : DEFAULT_NS
}
const startNs = initialNamespace()
setClientNamespace(startNs)

export interface Toast {
  id: number
  action: Action
  text: string
  reason: string
  leaving: boolean
}

export interface ComposerState { text: string; source: string; date: string; ctx: string }
export interface AskForm { q: string; ctx: string; asof: string }

interface Store {
  ns: string
  namespaces: NamespaceInfo[]
  snap: Snapshot | null
  error: string | null
  pending: number
  sending: boolean
  asking: boolean
  tab: TabId
  showAll: boolean
  scrubAt: number | null
  selectedId: string | null
  explain: Explain | null
  answer: Answer | null
  note: { title: string; text: string } | null
  toasts: Toast[]
  pulse: Record<string, number>
  autoplay: boolean
  timelapse: boolean
  composer: ComposerState
  askForm: AskForm

  setTab: (t: TabId) => void
  setNs: (ns: string) => Promise<void>
  loadNamespaces: () => Promise<void>
  createNamespace: (name: string) => Promise<string | null>
  setShowAll: (v: boolean) => void
  setScrub: (at: number | null) => void
  setComposer: (p: Partial<ComposerState>) => void
  setAskForm: (p: Partial<AskForm>) => void
  dismissError: () => void
  refresh: () => Promise<void>
  send: () => Promise<void>
  ask: (question?: string) => Promise<void>
  pick: (id: string | null) => Promise<void>
  review: (id: string, keep: boolean) => Promise<void>
  advance: (days: number) => Promise<void>
  demoNext: () => Promise<void>
  demoAll: () => Promise<void>
  chaos: (n?: number) => Promise<void>
  reset: () => Promise<void>
  registerSource: (name: string, trust: number, kind: string) => Promise<void>
  toggleAutoplay: () => void
  toggleTimelapse: () => void
  pushToasts: (ds: Decision[]) => void
}

const signature = (m: Snapshot['memories'][number]) =>
  [m.state, m.status, m.value, m.valid_to ?? '', m.review ? 1 : 0].join('|')

let toastSeq = 0
let apTimer: ReturnType<typeof setInterval> | null = null
let tlTimer: ReturnType<typeof setInterval> | null = null
let tickBusy = false
let prevSig = new Map<string, string>()

export const useStore = create<Store>((set, get) => {
  /** Run an async action; surface failures in the error banner instead of throwing into React. */
  const guard = async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    set((s) => ({ pending: s.pending + 1 }))
    try {
      return await fn()
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : e instanceof Error ? e.message : String(e)
      set({ error: msg })
      return undefined
    } finally {
      set((s) => ({ pending: s.pending - 1 }))
    }
  }

  const stopAutoplay = () => {
    if (apTimer) clearInterval(apTimer)
    apTimer = null
    set({ autoplay: false })
  }
  const stopTimelapse = () => {
    if (tlTimer) clearInterval(tlTimer)
    tlTimer = null
    set({ timelapse: false })
  }

  return {
    ns: startNs,
    namespaces: [],
    snap: null,
    error: null,
    pending: 0,
    sending: false,
    asking: false,
    tab: 'graph',
    showAll: true,
    scrubAt: null,
    selectedId: null,
    explain: null,
    answer: null,
    note: null,
    toasts: [],
    pulse: {},
    autoplay: false,
    timelapse: false,
    composer: { text: '', source: 'engineer-bob', date: '', ctx: '' },
    askForm: { q: '', ctx: '', asof: '' },

    setTab: (tab) => set({ tab }),

    loadNamespaces: async () => {
      try {
        const r = await api.namespaces()
        set({ namespaces: r.namespaces })
      } catch { /* the switcher still works with the active namespace alone */ }
    },

    setNs: async (ns) => {
      if (!NS_PATTERN.test(ns) || ns === get().ns) return
      stopAutoplay()
      stopTimelapse()
      setClientNamespace(ns)
      try { localStorage.setItem(NS_KEY, ns) } catch { /* storage blocked */ }
      try {
        const url = new URL(location.href)
        if (ns === DEFAULT_NS) url.searchParams.delete('ns')
        else url.searchParams.set('ns', ns)
        history.replaceState(null, '', url)
      } catch { /* ignore */ }
      prevSig = new Map()
      set({
        ns, snap: null, answer: null, explain: null, selectedId: null, note: null, scrubAt: null, pulse: {}, error: null,
        composer: { ...get().composer, text: '' },
      })
      await get().refresh()
      await get().loadNamespaces()
    },

    /** Creates (or opens) a namespace and switches to it. Returns an error message, or null on success. */
    createNamespace: async (name) => {
      const n = name.trim()
      if (!NS_PATTERN.test(n)) return 'Use 1–64 characters: letters, digits and . _ : @ - (start with a letter or digit)'
      try {
        await api.createNamespace(n)
      } catch (e) {
        return e instanceof Error ? e.message : String(e)
      }
      await get().setNs(n)
      await get().loadNamespaces()
      return null
    },
    setShowAll: (showAll) => set({ showAll }),
    setScrub: (scrubAt) => set({ scrubAt }),
    setComposer: (p) => set((s) => ({ composer: { ...s.composer, ...p } })),
    setAskForm: (p) => set((s) => ({ askForm: { ...s.askForm, ...p } })),
    dismissError: () => set({ error: null }),

    refresh: async () => {
      await guard(async () => {
        const snap = await api.state()
        const cur = new Map(snap.memories.map((m) => [m.id, signature(m)]))
        const pulse = { ...get().pulse }
        if (prevSig.size) {
          const t = performance.now()
          for (const [id, sig] of cur) if (prevSig.get(id) !== sig) pulse[id] = t
        }
        prevSig = cur
        set({ snap, pulse })
      })
    },

    pushToasts: (ds) => {
      ds.slice(0, 6).forEach((d, i) => {
        setTimeout(() => {
          const id = ++toastSeq
          const toast: Toast = { id, action: d.action, text: d.text, reason: d.reasons[0] ?? '', leaving: false }
          set((s) => ({ toasts: [...s.toasts, toast] }))
          setTimeout(() => set((s) => ({ toasts: s.toasts.map((t) => (t.id === id ? { ...t, leaving: true } : t)) })), 4200)
          setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), 4800)
        }, i * 260)
      })
    },

    send: async () => {
      const { composer } = get()
      const text = composer.text.trim()
      if (!text || get().sending) return
      set({ sending: true })
      await guard(async () => {
        const r = await api.talk({
          text, source: composer.source || 'unknown', observed_at: composer.date || null, context: splitList(composer.ctx),
        })
        set((s) => ({ composer: { ...s.composer, text: '' } }))
        if (r.kind === 'ask') set({ answer: r.result })
        else {
          get().pushToasts(r.decisions)
          await get().refresh()
        }
      })
      set({ sending: false })
    },

    ask: async (question) => {
      const { askForm } = get()
      const q = (question ?? askForm.q).trim()
      if (!q) return
      if (question !== undefined) set((s) => ({ askForm: { ...s.askForm, q } }))
      set({ asking: true })
      await guard(async () => {
        const answer = await api.ask({ question: q, context: splitList(askForm.ctx), as_of: askForm.asof || null })
        set({ answer })
      })
      set({ asking: false })
    },

    pick: async (id) => {
      if (!id) return set({ selectedId: null, explain: null })
      set({ selectedId: id })
      await guard(async () => set({ explain: await api.explain(id) }))
    },

    review: async (id, keep) => {
      await guard(async () => {
        await api.review(id, keep)
        await get().refresh()
        set({ explain: null })
      })
    },

    advance: async (days) => {
      await guard(async () => {
        await api.advance(days)
        await get().refresh()
      })
    },

    demoNext: async () => {
      await guard(async () => {
        const r = await api.demoNext()
        if (r.done) return
        set({ note: { title: r.title ?? '', text: r.note ?? '' } })
        get().pushToasts(r.decisions)
        await get().refresh()
      })
    },

    demoAll: async () => {
      stopAutoplay()
      await guard(async () => {
        await api.demoAll()
        set({ note: { title: 'Demo complete', text: 'All scenario steps applied. Ask questions, open the Timeline, check the Review queue.' } })
        await get().refresh()
      })
    },

    chaos: async (n = 12) => {
      await guard(async () => {
        const r = await api.chaos(n)
        const ds = r.items.flatMap((i) => i.decisions)
        get().pushToasts(ds.filter((d) => !['NEW', 'REINFORCE', 'NOOP', 'FLAG'].includes(d.action)))
        const conflicts = ds.filter((d) => ['REJECT', 'DISPUTE', 'REPLACE', 'RETRACT'].includes(d.action)).length
        set({
          note: {
            title: '🎲 Chaos injected',
            text: `${r.items.length} random statements from random sources. ${conflicts} real conflicts were decided automatically. Scrub the graph through time, check the Review queue, or ask about Server B / Gateway.`,
          },
        })
        await get().refresh()
      })
    },

    reset: async () => {
      stopAutoplay()
      stopTimelapse()
      await guard(async () => {
        await api.reset()
        prevSig = new Map()
        set({ pulse: {}, scrubAt: null, answer: null, explain: null, note: null, selectedId: null })
        await get().refresh()
      })
    },

    registerSource: async (name, trust, kind) => {
      await guard(async () => {
        await api.source(name, trust, kind)
        await get().refresh()
      })
    },

    toggleAutoplay: () => {
      if (apTimer) return stopAutoplay()
      set({ autoplay: true, tab: 'graph' })
      const tick = async () => {
        if (tickBusy) return
        if (!get().snap?.demo.next) return stopAutoplay()
        tickBusy = true
        await get().demoNext()
        tickBusy = false
      }
      void tick()
      apTimer = setInterval(() => void tick(), 2800)
    },

    toggleTimelapse: () => {
      if (tlTimer) return stopTimelapse()
      set({ timelapse: true })
      let n = 0
      tlTimer = setInterval(async () => {
        if (tickBusy) return
        tickBusy = true
        await get().advance(15)
        tickBusy = false
        if (++n >= 100) stopTimelapse()
      }, 450)
    },
  }
})
