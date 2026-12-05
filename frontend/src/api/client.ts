import type {
  AliasesResponse, AliasResult, Answer, CalibrationReport, CompareReport, FindResult, NamespaceCreated,
  NamespaceList, ReplayIndex, ReplayState, ChaosItem, ContextRequest, ContextResult, DemoStep, Explain, PreviewResult, Snapshot, StatementBody, TalkResult, Decision,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

// The active namespace is applied to every call in this one place (the store owns the choice).
export const NS_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:@-]{0,63}$/
export const DEFAULT_NS = 'default'
let currentNs = DEFAULT_NS
export const setClientNamespace = (ns: string): void => { currentNs = ns }
export const getClientNamespace = (): string => currentNs

const withNs = (path: string): string =>
  path.startsWith('/api/namespaces') ? path : `${path}${path.includes('?') ? '&' : '?'}ns=${encodeURIComponent(currentNs)}`

async function request<T>(rawPath: string, body?: unknown): Promise<T> {
  const path = withNs(rawPath)
  let res: Response
  try {
    res = await fetch(path, body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    throw new ApiError('Cannot reach the MemoryMesh server', 0)
  }
  let data: unknown = null
  try {
    data = await res.json()
  } catch {
    /* non-JSON body */
  }
  if (!res.ok) {
    const d = data as { error?: string; detail?: unknown } | null
    const detail = Array.isArray(d?.detail)
      ? (d!.detail as { msg?: string }[]).map((x) => x.msg).filter(Boolean).join('; ')
      : typeof d?.detail === 'string' ? d.detail : ''
    const msg = d?.error ?? (detail || `Request failed (${res.status})`)
    throw new ApiError(msg, res.status)
  }
  return data as T
}

export const api = {
  state: () => request<Snapshot>('/api/state'),
  explain: (id: string) => request<Explain>(`/api/explain?id=${encodeURIComponent(id)}`),
  ingest: (b: StatementBody) => request<{ decisions: Decision[] }>('/api/ingest', b),
  preview: (b: StatementBody) => request<PreviewResult>('/api/preview', b),
  talk: (b: StatementBody & { as_of?: string | null }) => request<TalkResult>('/api/talk', b),
  ask: (b: { question: string; context?: string[]; as_of?: string | null }) => request<Answer>('/api/ask', b),
  review: (id: string, keep: boolean) => request<{ ok: boolean }>('/api/review', { id, keep }),
  advance: (days: number) => request<{ now: string }>('/api/advance', { days }),
  source: (name: string, trust: number, kind: string) => request<{ ok: boolean }>('/api/source', { name, trust, kind }),
  chaos: (n: number, seed?: number) => request<{ items: ChaosItem[] }>('/api/chaos', { n, seed }),
  demoNext: () => request<DemoStep>('/api/demo/next', {}),
  demoAll: () => request<{ steps: DemoStep[] }>('/api/demo/all', {}),
  context: (b: ContextRequest) => request<ContextResult>('/api/context', b),
  calibration: (worlds = 12) => request<CalibrationReport>(`/api/calibration?worlds=${worlds}`),
  compare: (asOf?: string | null) => request<CompareReport>(`/api/compare${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ''}`),
  replayIndex: () => request<ReplayIndex>('/api/replay'),
  replayStep: (step: number) => request<ReplayState>(`/api/replay/${step}`),
  aliases: () => request<AliasesResponse>('/api/aliases'),
  addAlias: (alias: string, target: string) => request<AliasResult>('/api/aliases', { alias, target }),
  find: (query: string, k = 3) => request<FindResult>('/api/find', { query, k }),
  namespaces: () => request<NamespaceList>('/api/namespaces'),
  createNamespace: (name: string) => request<NamespaceCreated>('/api/namespaces', { name }),
  reset: () => request<{ ok: boolean }>('/api/reset', {}),
}
