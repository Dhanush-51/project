// Mirrors the backend JSON (backend/memorymesh/api, core/models.py, core/engine/views.py, query/*).

export type Action =
  | 'NEW' | 'REINFORCE' | 'REPLACE' | 'MODIFY' | 'COEXIST' | 'REJECT' | 'DISPUTE'
  | 'RESOLVE' | 'RETRACT' | 'BACKFILL' | 'FLAG' | 'NOOP' | 'UNPARSED'

export type MemState = 'current' | 'historical' | 'planned' | 'disputed' | 'rejected' | 'invalidated'
export type MemStatus = 'active' | 'disputed' | 'rejected' | 'invalidated'

export interface Scores {
  score: number
  time: number
  marker: number
  trust: number
  [k: string]: number
}

export interface Decision {
  id: string
  action: Action
  text: string
  source: string
  at: string
  memory_id: string | null
  targets: string[]
  reasons: string[]
  scores: Partial<Scores>
}

export interface Evidence {
  source: string
  observed_at: string
  text: string
  certainty: number
  kind: 'assert' | 'retract' | string
}

export interface Review {
  reason: string
  premise: string
}

export interface Memory {
  id: string
  subject: string
  attribute: string
  value: string
  context: string[]
  valid_from: string | null
  valid_to: string | null
  recorded_at: string
  status: MemStatus
  evidence: Evidence[]
  depends_on: string[]
  review: Review | null
  marker: string
  tense: string
  note: string
  // added by the snapshot
  display_subject: string
  pretty_attribute: string
  confidence: number
  base_confidence: number
  freshness: number
  state: MemState
  stale: boolean
}

export interface Entity {
  key: string
  name: string
}

export interface Edge {
  type: 'SUPERSEDES' | 'REFINES' | 'CONTRADICTS' | 'DEPENDS_ON' | string
  src: string
  dst: string
  note: string
}

export interface Source {
  name: string
  kind: string
  prior: number
  alpha: number
  beta: number
  trust: number
  confirmed: number
  contradicted: number
}

export interface DemoInfo {
  index: number
  total: number
  next: string | null
}

export interface Snapshot {
  now: string
  entities: Entity[]
  memories: Memory[]
  edges: Edge[]
  decisions: Decision[]
  decision_counts: Record<string, number>
  n_decisions: number
  params: Record<string, number | boolean>
  sources: Source[]
  review: string[]
  demo: DemoInfo
  namespace: string
}

// ---------------------------------------------------------------- answers
export interface Caveat {
  kind: 'conflict' | 'stale' | 'needs_review' | 'history' | 'rejected' | 'other_contexts' | 'none' | string
  text: string
}

export interface FactSource {
  name: string
  trust: number
  observed_at: string
  text: string
}

export interface Fact {
  id: string
  value: string
  attribute: string
  pretty_attribute: string
  confidence: number
  state: MemState
  status: MemStatus
  valid_from: string | null
  valid_to: string | null
  context: string[]
  stale: boolean
  review: Review | null
  note: string
  sources: FactSource[]
  history_count?: number
  /** calibrated chance of being correct (0.05–0.95); `confidence` is the raw, over-confident evidence strength */
  probability: number
}

export interface Change {
  kind: 'changed' | 'new' | 'ended'
  subject: string
  pretty_attribute: string
  context: string[]
  from: string | null
  to: string | null
  at: string | null
  source: string
  id: string
}

export interface Answer {
  kind: 'fact' | 'profile' | 'diff' | 'search'
  question: string
  at: string
  context: string[]
  subject: string | null
  subject_name?: string
  attribute: string | string[] | null
  facts: Fact[]
  history: Fact[]
  other_contexts: Fact[]
  rejected: Fact[]
  changes?: Change[]
  answer: string
  summary: string
  caveats: Caveat[]
  confidence: number | null
  confidence_label?: 'high' | 'medium' | 'low'
  probability: number | null
}

export interface TrustThreshold {
  plain: number | null
  change: number | null
}

export interface Counterfactual {
  memory_id: string
  applicable: boolean
  reason?: string
  belief?: string
  confidence?: number
  summary?: string
  caveat?: string
  /** minimum source trust that triggers the outcome; null = unreachable by a single report */
  thresholds?: { dispute: TrustThreshold; replace: TrustThreshold }
  sources?: Record<'dispute_plain' | 'dispute_change' | 'replace_plain' | 'replace_change', string[]>
}

export interface Explain {
  counterfactual: Counterfactual
  memory: Memory
  confidence: number
  state: MemState
  decisions: Decision[]
  relations: Edge[]
  narrative: string[]
}

// ---------------------------------------------------------------- request / response shapes
export interface StatementBody {
  text: string
  source?: string | null
  observed_at?: string | null
  context?: string[] | null
}

export type PreviewResult =
  | { kind: 'empty' | 'ask'; decisions: [] }
  | { kind: 'tell'; decisions: Decision[] }

export type TalkResult =
  | { kind: 'ask'; result: Answer }
  | { kind: 'tell'; decisions: Decision[] }

export interface ChaosItem {
  text: string
  source: string
  at: string
  decisions: Decision[]
}

export interface DemoStep {
  title?: string
  note?: string
  done?: boolean
  decisions: Decision[]
}

// ---------------------------------------------------------------- agent context
export interface ContextRequest {
  question?: string | null
  entity?: string | null
  max_tokens: number
  as_of?: string | null
}

export interface ContextFact {
  entity: string
  attribute: string
  state: string
  value?: string
  values?: string[]
  confidence?: number
  probability?: number
  memory_id?: string
}

export interface ContextResult {
  text: string
  approx_tokens: number
  max_tokens: number
  as_of: string
  entities: string[]
  facts: ContextFact[]
  omitted: number
}

// ---------------------------------------------------------------- calibration
export interface CalBin {
  range: [number, number]
  n: number
  mean_confidence: number
  accuracy: number
}

export interface CalMetrics {
  ece: number
  brier: number
  bins: CalBin[]
}

export interface SelectiveRow {
  min_confidence: number
  coverage: number
  accuracy: number
}

export interface CalibrationReport {
  n: number
  accuracy: number
  brier_no_skill: number
  raw: CalMetrics
  calibrated: CalMetrics
  selective: SelectiveRow[]
  note: string
}

// ---------------------------------------------------------------- namespaces
export interface NamespaceInfo {
  name: string
  memories: number
  decisions: number
}

export interface NamespaceList {
  default: string
  namespaces: NamespaceInfo[]
}

export interface NamespaceCreated {
  name: string
  created: boolean
  memories: number
}

// ---------------------------------------------------------------- compare with naive memories
export interface CompareCell {
  value: string | null
}

export interface CompareRow {
  entity: string
  attribute: string
  pretty_attribute: string
  memorymesh: { value: string | null; state: string; confidence: number | null; note?: string }
  overwrite: CompareCell
  latest: CompareCell
  differs: { overwrite: boolean; latest: boolean }
  why: string[]
}

export interface CompareReport {
  as_of: string
  rows: CompareRow[]
  summary: {
    slots: number
    overwrite_differs: number
    latest_differs: number
    either_differs: number
    history_preserved: number
  }
  note: string
}

// ---------------------------------------------------------------- replay
export interface ReplayStepInfo {
  step: number
  at: string | null
  label: string
  actions: Action[]
  source: string
}

export interface ReplayIndex {
  total: number
  steps: ReplayStepInfo[]
}

export interface ReplayMemory {
  id: string
  subject: string
  display_subject: string
  attribute: string
  pretty_attribute: string
  value: string
  context: string[]
  status: MemStatus
  state: MemState
  valid_from: string | null
  valid_to: string | null
  review: boolean
  depends_on: string[]
}

export interface ReplayState {
  total: number
  step: number
  at: string | null
  label?: string
  memories: ReplayMemory[]
  edges: { type: string; src: string; dst: string }[]
  decisions: Decision[]
  changed?: string[]
}

// ---------------------------------------------------------------- entities & aliases
export interface EntityInfo {
  key: string
  name: string
  aliases: string[]
  memories: number
}

export interface AliasSuggestion {
  a: string
  b: string
  score: number
  reason: string
}

export interface AutoMerge {
  alias: string
  target: string
  score: number
  reason: string
  auto: boolean
}

export interface AliasesResponse {
  entities: EntityInfo[]
  suggestions: AliasSuggestion[]
  auto_merges: AutoMerge[]
}

export interface AliasResult {
  ok: boolean
  alias: string
  target: string
  moved: number
  conflicts: number
}

export interface FindResult {
  query: string
  matches: { entity: string; name: string; score: number }[]
}
