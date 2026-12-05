# MemoryMesh UI

Typed React + Vite front end for the MemoryMesh API (`../backend`). No UI framework; state is a single zustand store;
styling is plain CSS with design tokens (light/dark follows the OS).

## Run

```bash
# 1. backend (from ../backend)
python -m memorymesh serve            # http://127.0.0.1:8765  (also hosts frontend/dist if built)

# 2a. dev server with hot reload (proxies /api -> :8765)
npm install
npm run dev                           # http://localhost:5173

# 2b. or build once and let the backend serve it
npm run build                         # -> dist/
```

Scripts: `dev`, `build` (typecheck + bundle), `typecheck`, `preview`.

Views beyond the graph: **Agent context** (`POST /api/context`: token-budgeted, copy-ready memory block for an agent prompt,
refreshes as memory changes) and **Calibration** (`GET /api/calibration`: reliability diagram, ECE/Brier raw vs calibrated,
selective-accuracy table; the first call simulates worlds and takes a few seconds, then it is cached). Answers headline the
calibrated `probability` ("~72% likely correct") with the raw `confidence` as secondary detail, and the explain panel shows
"What would flip this?" (`counterfactual` from `/api/explain`).

**Namespaces.** Memory is isolated per namespace (`?ns=`, default `default`). The header switcher lists existing namespaces and
creates new ones (`+ New`, validated against `^[A-Za-z0-9][A-Za-z0-9._:@-]{0,63}$`); the active one is always badged. The choice
is kept in the store, `localStorage` and the `?ns=` URL param, and `api/client.ts` appends `ns` to every request in one place.
Switching clears answers, selection, preview text, time-travel and replay, then reloads state.

More tabs: **vs naive memory** (`/api/compare`: overwrite memory and latest-timestamp log next to MemoryMesh, differing cells
flagged with colour *and* a "≠ differs" label, per-row reasons, as-of date), **Replay** (`/api/replay`, `/api/replay/{step}`:
slider with play/pause/step/speed, the graph as it was at that step with changed memories pulsing, and each decision's score
waterfall against the reject/replace thresholds), **Entities** (`/api/aliases`, `/api/find`: aliases, automatic merges,
look-alike suggestions with Merge, manual alias form with moved/conflict feedback, and find-by-description). Answers show an
"Interpreted as …" info chip when a description was matched to an entity, and a muted note for an unknown attribute.

Deep links: `/?text=…&src=…&date=YYYY-MM-DD&go=1` prefills (and with `go=1` sends) the composer;
`#graph | #timeline | #table | #review | #compare | #replay | #entities | #context | #calibration` opens a tab (and is kept in sync as you switch tabs).

## Layout

```
src/
  api/        types.ts mirrors the backend JSON; client.ts is the typed fetch wrapper (errors -> ApiError)
  store/      useStore.ts: server snapshot, selection, scrub time, toasts, busy flags, all actions
              (refresh/send/ask/pick/review/advance/demo/chaos/reset/source, autoplay + time-lapse timers)
  lib/        pure helpers: graphLayout (force sim), drawGraph (canvas), visibility (time-travel state),
              quick (suggested questions), intent (ask-vs-tell), colors, format
  hooks/      useDebounced, useAnimationFrame, useElementSize, useQueryParams (deep links)
  components/
    header/   Header, NamespaceSwitcher, Controls (time-lapse, chaos, demo, reset), StatsStrip
    composer/ Composer, PreviewPanel (debounced dry run + score gauge), DemoNote
    ask/      AskPanel, AnswerCard (fact / profile / diff / search), DecisionLog
    center/   CenterPanel (tabs), GraphPanel + GraphCanvas (prop-driven; also used by Replay) + TimeTravel, TimelinePanel, MemoryTable,
              ReviewQueue, ExplainPanel + CounterfactualPanel, ComparePanel, ReplayPanel, EntitiesPanel, ContextPanel,
              CalibrationPanel + ReliabilityDiagram
    sources/  SourcesPanel (learned trust, register/re-prior a source)
    common/   Badge, ConfBar, Probability (calibrated headline + tooltip), ScoreGauge, ScoreBreakdown, DecisionItem
  styles/     tokens.css, base.css, layout.css, components.css
```

Data flow: components read slices of the store; actions call `api/client`, then `refresh()` the snapshot. The graph
canvas keeps its layout outside React (module cache + refs) and only redraws when something changed or a pulse is active.
