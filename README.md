# MemoryMesh — conflict-aware long-term AI memory

Most agent memory is `store → retrieve → generate`. MemoryMesh adds the missing step: **belief revision**.
For every new statement it decides whether to **replace, modify, coexist with, reinforce, or reject** what it
already believes, and it records *why*, with numbers.

```
"Server A uses Python 3.10."          →  NEW        3.10 valid from 2024-01-10
"Server A migrated to Python 3.12."   →  REPLACE    3.10 becomes *historical* (ends 2024-06-01); 3.12 is *current*
"Server A uses Python 3.9." (rumor)   →  REJECT     quarantined, kept for audit
```

## Quick start (5 minutes)

**You need:** Python 3.9+ and Node.js 18+ (Node is only needed to build the web UI).

**1. Get the code**
```bash
git clone https://github.com/Dhanush-51/project.git
cd project
```

**2. Install the backend** (the engine itself needs nothing; the web server needs two packages)
```bash
cd backend
pip install fastapi uvicorn
```

**3. Build the web UI** (once)
```bash
cd ../frontend
npm install
npm run build
cd ../backend
```

**4. Start it**
```bash
python -m memorymesh serve
```
Open **http://127.0.0.1:8765** in your browser.

**5. Try it** (in the web page)
1. Click **⏯ Autoplay story** (or **Run all**) in the header to play the 19-step story with deliberately conflicting facts.
2. Type `Server A migrated to Python 3.12.` in the box: a live preview shows what memory *would* do before you save it. Press **Remember ✍** to commit it.
3. Type a question (button turns into **Ask memory ❓**): `What Python version does Server A use?`, `Tell me about Server A`, or `What changed for Server A since 2024-05-01?`.
4. Click any memory in the graph, then **why?**, to see its sources, scores and "what would flip this".

**No browser? No Node?** Skip steps 3 and 4 and run `python -m memorymesh demo` for a narrated run in the terminal.

**Developing the UI** (live reload): run the backend as above, then in another terminal `cd frontend && npm run dev` and open http://localhost:5173.

**Everything else is optional** (`bench`, `simulate`, `calibration`, `perf`, tests): they only measure the engine, and none is needed to use it. See *Run it* below.

If a port is busy: `python -m memorymesh serve --port 9000`.

## Use it as an AI agent's memory (MCP + Gemini)

MemoryMesh ships an **MCP server**, so any MCP-capable AI can use it directly as long-term memory (Gemini CLI, Cursor, or your own
agent). The split of work: **the AI understands language** and sends structured claims; **MemoryMesh does the belief revision**
(replace, modify, coexist, reinforce, reject, dispute), keeps history and provenance, and tells the AI what it may and may not assert.

**You need a Gemini API key** for anything that calls a model (the live test, the optional extractor): create one at
https://aistudio.google.com/apikey and set it in your shell. The key is read from the environment only; nothing in this repo stores it.
```powershell
$env:GEMINI_API_KEY = "your-key"        # PowerShell      (bash: export GEMINI_API_KEY=your-key)
$env:GEMINI_MODEL = "gemini-2.5-flash"  # optional; this is the default
pip install mcp google-genai            # or: pip install -e "backend[agent]"
```
The memory engine, the web app and `agent-demo` need **no key**.

**Connect it to Gemini CLI:** the repo's `.gemini/settings.json` registers the server when you start Gemini CLI from the repo root.
Or add the same block to your own `~/.gemini/settings.json` (use your real path):
```json
{ "mcpServers": { "memorymesh": {
    "command": "python", "args": ["-m", "memorymesh", "mcp"],
    "env": { "PYTHONPATH": "C:/path/to/project/backend" } } } }
```
*(I could not run Gemini CLI here, so this config follows its documented format but is untested. The server itself is verified over
a real MCP stdio connection.)*

**What the AI gets** (the server also sends the usage protocol to the model as instructions, and as a `memory_protocol` prompt):

| Tool | Use |
|---|---|
| `agent_context` | best first call: token-budgeted briefing, disputes and stale facts first |
| `recall_fact` | exact entity + attribute: current value, confidence, sources, full history, values a correction showed were never true, `as_of` time travel, guidance on what is safe to assert |
| `recall`, `profile`, `what_changed` | natural-language lookup, everything about an entity, change feed since a date |
| `remember_claims` | write structured claims (`marker=change` / `correction`, `valid_from`, `context`, `because`); returns each decision with a plain-English `meaning` |
| `remember_text` | fallback: the built-in rule parser |
| `explain_memory`, `review_queue`, `resolve_review` | why is this believed, what needs a human, settle it |
| `list_attributes`, `list_sources`, `set_source_trust` | shared vocabulary and source reliability |
| `find_entity`, `list_entities`, `add_alias` | resolve a description to an entity, see aliases and possible duplicates, merge two names |
| `list_namespaces` | all isolated memories; every other tool takes an optional `namespace` (e.g. `user:alice`) |

**See it without a model:** `python -m memorymesh agent-demo` spawns the server and plays the tool calls an agent would make over a real
MCP connection (conflicts, a rumor, a dispute, a scoped fact, a correction, then the briefing, time travel and provenance).
Add `--ui` to write into the web app's data dir, then `python -m memorymesh serve` to watch that memory in the browser. The web app and
the MCP server share one state file and pick up each other's writes (detected by a revision token written at the start of every save).

**Live-model test (Gemini):** `python -m memorymesh live-test` runs 9 fresh Gemini conversations, each against a fresh MCP server
process, sharing nothing but the memory file: 6 messages to remember (a wiki fact, a migration, a Slack rumor, a two-source
disagreement, a wrong location and its correction) and 3 questions. It then checks the memory state, which tools and markers the model
chose, and what it told the user (`--only N` runs one session, `--model` picks the model). One run makes about 25-40 API calls.

**Status of the Gemini path, plainly:** the loop, the schema conversion, retries and the extractor are covered by 8 offline tests that use a
scripted stand-in for the model (the MCP server, tools and memory are real). **I have not run it against the real Gemini API**: that needs
your key, so the live test has not been run on Gemini yet. An earlier version of this test ran against a different model and found two
real problems that are now fixed for every model: (1) "was Cork ever correct?" got *"I can't tell"* because values a correction showed
were never true were stored but not exposed to the agent; (2) the agent was shown two different numbers (raw confidence and a calibrated
probability) and over-hedged. It also showed that the tool descriptions steer the model well (it chose `marker='change'` for migrations
and `marker='correction'` for corrections, and named honest sources). Gemini-specific fix made in advance: Gemini's schema converter
drops the description of any nullable parameter, so no tool parameter is nullable (a test enforces it).

**Optional Gemini extractor:** `GeminiExtractor` (`memorymesh.nlp`) is a drop-in for the rule extractor on free-form text, using Gemini's
structured output: `MemoryMesh(extractor=GeminiExtractor())`. Failures become `UNPARSED` instead of crashing ingest.

*Honest limits:* how well Gemini extracts claims and follows the protocol is unmeasured until you run the live test. The calibrated
`probability` is exposed by the web API and UI only; agents get the raw `confidence` plus a label, because the calibration map was fitted
on a harsh simulation and made a fact from a trusted source read as "34% likely correct". Two processes writing at the same moment can
overwrite each other (last write wins); this is built for one user and one agent.

## Architecture

```
pro/
├─ backend/                      Python 3.9+
│  ├─ pyproject.toml             core has ZERO dependencies; `[api]` extra adds FastAPI/uvicorn
│  ├─ memorymesh/
│  │  ├─ core/                   domain (pure stdlib)
│  │  │  ├─ models.py params.py schema.py trust.py calibration.py
│  │  │  └─ engine/              the engine, split by responsibility and composed as mixins
│  │  │     mesh.py (facade) · store.py (indexes, clock, aliases) · confidence.py (noisy-OR, decay, learned volatility)
│  │  │     scoring.py (conflict score) · pipeline.py (ingest, scoped dry-run preview) · revision.py (the decisions)
│  │  │     review.py (dependency propagation, review queue) · views.py (snapshot) · persistence.py (atomic JSON)
│  │  ├─ nlp/extractor.py        rules → structured claims (optional LLM extractor, untested)
│  │  ├─ query/                  ask · lookup · compose · profile · diff · explain · intent · context · counterfactual
│  │  ├─ eval/                   benchmark · handwritten · generated · simulate · tune · perf · baselines
│  │  ├─ agent/                  MCP server for AI agents: tools · server · gemini (agent loop) · live_test · demo
│  │  ├─ demo/                   story (19-step demo) · chaos · cli
│  │  ├─ api/                    FastAPI: main (factory) · routes/ · service (state, locking, debounced save) · schemas · config
│  │  └─ cli.py                  `python -m memorymesh <command>`
│  └─ tests/                     95 tests (extractor, engine, dynamics, core, eval, output features, API, agent/MCP, Gemini, entities, replay, compare, semantic, namespaces)
└─ frontend/                     Vite + React + TypeScript (typed API client, store, components)
```

Dependency rule, one direction only: `api → query → core ← nlp`, and `eval`/`demo` sit on top of `core + query`.
Nothing in `core` knows about HTTP, the UI or the evaluation harness.

## Run it

```bash
# backend  (Python)
cd backend
pip install -e ".[dev]"                  # or just: pip install fastapi uvicorn   (the core needs nothing)
python -m memorymesh serve               # API + built UI on http://127.0.0.1:8765   (API docs: /docs)
python -m memorymesh demo                # narrated CLI walk-through (19 steps)
python -m memorymesh mcp                 # MCP server (stdio) for AI agents
python -m memorymesh agent-demo          # a scripted agent using it over MCP (add --ui to see it in the web app)
python -m memorymesh live-test           # a REAL Gemini model using it over MCP (needs GEMINI_API_KEY)
python -m memorymesh bench               # 18 hand-written conflict scenarios vs. naive memories
python -m memorymesh generated 200       # 1,000 randomised scenarios from templates
python -m memorymesh simulate            # held-out ground-truth simulation (noisy, changing world)
python -m memorymesh perf                # throughput / latency at 1k–16k statements
python -m memorymesh calibration         # is confidence honest? (add --fit to refit the probability map)
python -m memorymesh tune                # parameter search (train seeds) -> report (test seeds)
python -m unittest discover -s tests -t .
ruff check . && ruff format --check .

# frontend (Node 18+)
cd frontend
npm install
npm run dev                              # http://localhost:5173, proxies /api to :8765
npm run build                            # -> frontend/dist, served by the backend at /
```

Environment: `MEMORYMESH_DATA` (state dir, default `backend/data`), `MEMORYMESH_STATIC` (UI dir), `MEMORYMESH_HOST`, `MEMORYMESH_PORT`.

## HTTP API

| | |
|---|---|
| `GET /api/state` | full snapshot: memories, edges, decisions, sources, review queue, decision counts, demo cursor |
| `POST /api/talk` | one box: a statement is remembered, a question is answered |
| `POST /api/ingest` · `/api/preview` | remember · dry-run (what *would* happen; nothing committed) |
| `POST /api/ask` | structured answer: `fact` / `profile` / `diff`, with `summary`, `confidence`, typed `caveats` |
| `GET /api/explain?id=` | provenance and the numeric reasoning behind one memory, plus its counterfactual |
| `POST /api/context` | token-budgeted, LLM-ready Markdown: what an agent may assert and what it must hedge |
| `GET /api/counterfactual?id=` | the cheapest contradicting evidence that would flip a belief |
| `GET /api/calibration` | reliability tables: raw confidence vs calibrated probability (held-out simulated worlds) |
| `POST /api/review` · `/api/advance` · `/api/source` | resolve a review item · move the clock · register a source |
| `POST /api/chaos` · `/api/demo/next` · `/api/demo/all` · `/api/reset` | colliding-statement generator · guided demo · reset |
| `GET /api/compare?as_of=` | the same stream through an overwrite memory, a latest-timestamp log and MemoryMesh: where do they disagree, and why |
| `GET /api/replay` · `/api/replay/{step}` | step-by-step history: the graph exactly as it was after each operation, with that step's decisions and score breakdown |
| `GET/POST /api/aliases` | entities, their aliases, automatic fuzzy merges, look-alike suggestions · declare two names the same entity |
| `POST /api/find` | which entity does this description refer to? (`"that box in Dublin"`), ranked with similarity |
| `GET/POST /api/namespaces` | isolated memories per user / agent / project |

Every endpoint above also takes `?ns=<namespace>` (default `default`). Request bodies are validated with pydantic.

Bad input → 422; errors are `{"error": "..."}`. OpenAPI at `/docs`.

## What it does (mapped to the challenge)

| Requirement | Implementation |
|---|---|
| Temporal validity | Bitemporal: validity interval (`valid_from/valid_to`, world time) + `recorded_at`. Old values are closed, never deleted. `ask(..., as_of=…)` time-travels. |
| Source provenance | Every memory keeps its evidence (source, time, sentence). Sources have a **learned reliability** (Beta posterior): confirmed → up, caught wrong → down. |
| Confidence | Noisy-OR over *independent* sources (same-source repeats add nothing), each piece of evidence discounted by `exp(-λ·age)` where **λ is learned per attribute** from the changes actually observed. |
| Contradictions | `score = recency + explicit-change language + evidence gap`. ≥ 1.0 **REPLACE**, ≤ −0.6 **REJECT**, between → **DISPUTE** until evidence resolves it. Rejected claims are revived if a *fresh* claim corroborates them. |
| Context | `in staging`… scopes a fact; different context ⇒ **COEXIST**; queries prefer the matching scope and say when they fall back. |
| Dependencies | `"X because Y"` creates `DEPENDS_ON`. When Y stops holding, X is flagged, loses confidence and lands in a review queue (transitive). |
| Memory graph | Entities → memories with `SUPERSEDES / REFINES / CONTRADICTS / DEPENDS_ON` edges. |
| Context-aware retrieval | Entity + attribute resolution, context scoping, as-of/window queries, history, profile, diff, staleness and review warnings. |

Decisions: `NEW · REINFORCE · REPLACE · MODIFY · COEXIST · REJECT · DISPUTE · RESOLVE · RETRACT · BACKFILL · FLAG · NOOP · UNPARSED`.
Also handled: correction vs. change (“Actually…” ⇒ old value was *never true*), rollbacks, scheduled future changes, opinion
flips, multi-valued attributes, hedging, pronouns, aliases, `from X to Y`, units (`32768 MB` ≡ `32 GB`), status synonyms (`online` ≡ `up`).

The UI: dry-run preview with a score gauge while you type, one smart box, an animated graph with a time-travel slider,
timeline scrubber, time-lapse, chaos injection, autoplay of the 19-step story, profile and diff cards.

## Output features

- **`probability` next to `confidence`.** `confidence` is an evidence-strength score. Measured on 767 held-out simulated answers
  it ranks well (accuracy rises from 66.6% to 76.8% when you keep only answers ≥ 0.9) but is over-confident as a probability:
  answers it called ~0.96 were right 72% of the time (ECE 0.256, Brier 0.257, *worse* than the 0.222 of always predicting
  the base rate). Every answer and fact therefore also carries `probability`, from a monotone (isotonic) map fitted on
  *training* worlds: held-out ECE 0.036, Brier 0.170. The map was fitted on simulated streams (location facts) only. Treat the
  absolute numbers as indicative and refit on your own outcomes (`python -m memorymesh calibration --fit`).
- **"What would flip this?"** (`counterfactual`). For a current belief, the minimum source trust at which one contradicting report
  would open a dispute or replace it, for a plain report and for an explicit change report ("migrated to …"), and which
  registered sources clear each bar. It scores a hypothetical claim with the engine's own `_score`, and a test checks the
  thresholds against real ingest (just above the bar replaces, just below does not). Nothing is written to the mesh.
- **LLM-ready context block** (`/api/context`). Markdown under a token budget, warnings first (DISPUTED / STALE / needs review),
  then confident facts with calibrated probabilities, then recent history, with an explicit "do not assert disputed values" rule.

## Entities, namespaces, comparison, replay, description lookup

- **Entity matching.** `srv-a`, `ServerA` and `Server A` resolve to one entity: names are normalised (separators, camelCase,
  abbreviations like srv/svc/db/gw) and typo-level differences between words merge automatically (similarity >= 0.88, stdlib
  `difflib`). It is deliberately conservative, because a wrong merge silently corrupts memory while a missed one only costs a duplicate:
  identifier tokens (the `A` in `Server A`, `v2`, `node10`) must match **exactly**, so `Server A` never merges with `Server B`; a tie
  between two candidates is never guessed. Weaker look-alikes (`Alice` / `Alicia`) are only *suggested*. Automatic merges are recorded
  (and shown) so they can be audited. `add_alias` merges by hand: memories move across, and if two live values then conflict they become
  a DISPUTE instead of one silently winning. Switch off with `Params(fuzzy_entities=False)`.
- **Namespaces** give each user, agent or project an isolated memory (`?ns=user:alice`, or `namespace=` on every MCP tool): entities,
  memories, sources and history never cross. `default` keeps the original file; others live under `data/spaces/`. Names are validated
  (no path tricks) and capped at 200.
- **Side-by-side comparison** reconstructs two common designs from the decision log, so nothing is stored or can drift: an *overwrite*
  memory (last message wins, whatever its source, scope or age) and a *latest-timestamp log*. Rows where they disagree with MemoryMesh come
  with the reason (e.g. "the last message was a Slack rumor; MemoryMesh rejected it: ..."). No ground truth exists in a live stream, so
  "differs" is not "wrong": read the reason.
- **Decision replay.** Every operation records a light state patch, so any step can be rebuilt exactly (graph, statuses, validity, the
  decisions and their score breakdown) without re-running anything. Dry-run previews leave no trace. Memories saved before this feature
  have no history to replay; new statements are recorded.
- **Finding an entity from a description** (`"that box in Dublin"`) uses idf-weighted word coverage + cosine over a small document per
  entity (names, attributes, values, the attribute's everyday words), with stemming and near-miss spellings. Default is stdlib-only and
  lexical, **not** truly semantic: it links words that appear in memory and will not link "the machine in the Irish capital" to Dublin.
  A capitalised name in the description (`Oslo`) must exist exactly in the entity or it is vetoed. `MEMORYMESH_EMBEDDER=gemini` plugs in
  Gemini embeddings (offline-tested only, never run against the real API). Matches are flagged "interpreted" in the answer.
  Measured with `python -m memorymesh semantic-eval` (my own hand-written world of 6 entities, not a benchmark):

  | query set | found | wrong entity | non-existent things matched |
  |---|---|---|---|
  | dev (used to tune) | 10/10 | 0 | 0/3 |
  | held-out (I saw its misses while designing) | 9/10 | 0 | 0/6 |
  | fresh #1 (a false positive led to a rule change) | 10/12 | 0 | 0/6 |
  | **fresh #2 (written blind, run once)** | **9/12** | **0** | **0/6** |

  The exact-name lookup alone found 0 of 12 on fresh #2. Every miss is a safe "no confident match", never a wrong answer. I tuned
  against the first three sets, so the last row is the honest number; the filler-verb list was extended afterwards (no change on that set).
- **A pre-existing bug found on the way:** "Where does Bob work?" used to answer with Bob's Python version when no employer was stored.
  It now says "no employer recorded" and lists what is known.

## Engine design notes

**Speed.** Slot / subject / dependents indexes replace full scans; dry-run preview clones only the touched slots (not the
whole mesh); evidence is compacted (no confidence change); persistence is atomic and debounced.

| statements in memory | ingest/s | `ask` ms | preview ms |
|---|---|---|---|
| 1,000   — before → after | 6,566 → 10,610 | 0.23 → 0.17 | 29.8 → 0.24 |
| 4,000   — before → after | 3,907 → 11,170 | 0.39 → 0.17 | 121.6 → 0.24 |
| 12,000  — before → after | 773 → **11,472** | 3.21 → **0.15** | 536.9 → **0.25** |

These are single-machine numbers and noisy: re-running the same build varies by roughly ±40% on ingest/s. Treat them as
order-of-magnitude. What does not vary is the shape: throughput stays flat as memory grows (it used to degrade ~14×).
A test asserts preview ≡ real ingest (actions *and* scores).

**Accuracy on noisy streams.** My hand-written benchmark said 100%, which hid a weakness. I built a ground-truth simulator
(hidden true values that really change; sources with hidden reliabilities, stale reports, late delivery) with *disjoint*
train/test seeds. First result: **MemoryMesh scored 36% vs. 60–64% for trivial baselines.** Diagnosis found two causes:
1. *Entrenchment*: an old value with many confirmations rejected correct reports of a new value, because confidence
   ignored how fast the world changes. Fix: discount each piece of evidence by age and **learn the change rate λ per
   attribute** (`half-life = ln2/λ`) from observed changes, with the schema's half-life as a Bayesian prior.
2. *A real bug*: a fresh `"moved to Dublin"` was scored with the timestamp/wording of an old *rejected* “Dublin” memory.
   Fix: judge the claim by its own time and marker. Regression-tested.

Held-out simulation, 24 worlds (seeds 100–123; the engine never sees truth or source reliabilities):

| method | final state | as-of queries |
|---|---|---|
| **MemoryMesh** | 63.5% | **67.5%** |
| majority vote of last 5 reports | 64.1% | 66.3% |
| oracle-weighted vote (cheats: knows true reliabilities) | 65.1% | 61.3% |
| latest report by time | 59.9% | 63.4% |
| overwrite (last delivered) | 59.9% | 60.8% |

Learned source trust vs. hidden reliability: Spearman ρ = 0.69. Ablation on the same worlds:

| configuration | final | as-of |
|---|---|---|
| 1. fixed 2-year half-life (+ the bug fix) | 46.4% | 56.4% |
| 2. + per-evidence age decay | 45.8% | 55.4% |
| 3. + **learned volatility** | **64.1%** | **67.5%** |
| 4. + re-examine rejected hypotheses (defaults) | 63.5% | 67.5% |

**Read this honestly**
- Step 4 is neutral on this benchmark; it is kept because it is principled, not because it measured better.
- This world is inherently noisy: an *idealised* Bayesian forward filter given the **true** change rate and **true**
  reliabilities only reached ~60% final, so ~64% is near the ceiling here. MemoryMesh **ties** the best simple
  baseline on final state and is slightly ahead on as-of queries. Its advantage over a vote is everything else:
  provenance, history, contexts, dependencies, explanations, and calibrated *“I don't know / conflict”* answers.
- Negative results kept in the code: a log-likelihood-ratio evidence model (`Params.llr_support`) did **worse** and broke a
  scenario, so it is off by default. Random search over 8 parameters (`memorymesh tune`) found only +1.7 pts on test
  while dropping the scenario benchmark to 96%, so tuned values were **not** adopted.
- Two scenario suites, both written by me. The 18 hand-written scenarios (47/47 decisions, 37/37 answers vs. 46% / 57% for
  overwrite / append-latest) are a regression floor. `memorymesh generated` instantiates five of those shapes with random
  entities, values, dates and gaps (1,000 scenarios, 100%) — it checks robustness to surface variation, not new reasoning.
  The simulator is the only held-out evidence.
- **A measured cliff:** a low-trust rumor (0.35) arriving ≤16 days after a trusted change is REJECTed every time; from ~17 days it
  turns into a DISPUTE and from 20+ days always. Recency starts to outweigh the trust gap. That threshold is hand-set, not learned,
  and the generated suite caps the gap at 16 days (`RUMOR_MAX_GAP`) — raise it to see the failures.

## Known limits

- The default extractor is rules, not an LLM: reliable on supported sentence shapes, reports `UNPARSED` instead of
  guessing on free-form prose. `GeminiExtractor` is a drop-in but **untested against the real API** here (needs `GEMINI_API_KEY`).
- Decision weights (`memorymesh/core/params.py`) are hand-set; tuning gains were within overfitting range.
- Learned volatility needs observed changes; with few observations it stays close to the schema prior.
- Event time defaults to observation time when a statement carries no date.
- Refinement uses token prefix/subset (`Germany ⊂ Berlin, Germany`); `Berlin` vs `Berlin, Texas` would also look like one.
- Retrieval is entity/attribute based (no embeddings): exact, but the question must name a known entity.
- Single process, JSON-file persistence (atomic, debounced); not built for concurrent writers.

```python
from memorymesh import MemoryMesh, ask
m = MemoryMesh(); m.sources.register("wiki", 0.65); m.sources.register("engineer", 0.8)
m.ingest("Server A uses Python 3.10.", "wiki", "2024-01-10")
m.ingest("Server A migrated to Python 3.12.", "engineer", "2024-06-01")
print(ask(m, "What Python version does Server A use?")["summary"])
print(m.preview("Server A uses Python 3.9.", "rumor", "2024-06-20")[0].action)   # dry run -> REJECT
```
