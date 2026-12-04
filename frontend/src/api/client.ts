import type {
  Answer, CalibrationReport, ChaosItem, ContextRequest, ContextResult, DemoStep, Explain, PreviewResult, Snapshot, StatementBody, TalkResult, Decision,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, body?: unknown): Promise<T> {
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
    const msg = d?.error ?? (typeof d?.detail === 'string' ? d.detail : `Request failed (${res.status})`)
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
  reset: () => request<{ ok: boolean }>('/api/reset', {}),
}
