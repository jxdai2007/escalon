# escalon Dashboard UI — Design Spec

**Layer:** 6 of 7 (escalon platform build stack)
**Status:** APPROVED (post-brainstorm, 2026-04-24)
**Related:** Layer 2 autoresearch loop (shipped — see `2026-04-24-autoresearch-loop-design.md`). Consumes Layer 2's event stream + storage via REST+SSE.

---

## 0. Context

Frontend build is outsourced to a teammate using Claude Design. This spec locks the **integration contract** (routes, API surface, data shapes, state) precisely so Claude Design output slots cleanly into the backend. Pixel-level visual decisions are delegated to the teammate + Claude Design, guided by a Modal-inspired aesthetic reference (to be scraped via Firecrawl into a separate `design-system.md` handoff doc).

**Locked brainstorm decisions:**

| Q | Decision |
|---|---|
| Q1 scope | Loop viewer + loop list + wizard (3 routes) |
| Q2 routing | URL-routed SPA (React Router 6) — deep-linkable, no reloads |
| Q3 style | Modal (modal.com) aesthetic — monospace-forward, warm off-black, green accent |
| Q4 viewer layout | Tree center + sticky right rail (events / current-best / directive) |
| Q5 node detail | Right-side slide-in panel (420px, overlays right rail, ESC to close) |
| Q6 tree render | SVG graph via React Flow (`@xyflow/react`) |
| Q7 wizard | 3 steps — Agent, Eval Data, Budget+Start |
| Q8 list view | Dense table + per-row sparkline |

---

## 1. Tech Stack

```
React 18 + TypeScript
Vite (dev server + build)
React Router 6 (routing)
Tailwind CSS v4 (CSS vars for tokens)
@xyflow/react (tree viz)
@tanstack/react-query (API fetching/cache)
zustand (global state)
EventSource (native SSE, no dep)
```

**Dev command:** `cd escalon-web && npm run dev` → port 5173, proxies `/api/*` → `http://localhost:8000`.

---

## 2. Routes

```
/                  → LoopList page
/new               → NewLoop wizard (3 steps)
/loops/:loop_id    → LoopViewer page
```

Default `/` route redirects to `/new` if no loops exist yet.

---

## 3. Page-level layout

Every page uses the same shell:

```
┌──────────┬─────────────────────────────────────────┐
│ Sidebar  │ Header                                  │
│ 240 px   ├─────────────────────────────────────────┤
│ fixed    │ Main pane (route outlet)                │
│          │                                         │
└──────────┴─────────────────────────────────────────┘
```

**Sidebar (240px fixed, persists across routes):**
- Logo + tagline
- `+ New Loop` primary CTA → `/new`
- "Recent" section: 5 most recent loops (status dot, name, iter + best-delta)
- Active loop highlighted with accent-green left border
- "view all →" link → `/`

**Header (56px, per-route content):**
- `/`: title "loops" + filter chips (status, archetype)
- `/new`: title "new loop" + step indicator (`1 of 3 · agent`)
- `/loops/:id`: loop name, iter count / cost / wall time, status dot, `[pause]` `[halt]` buttons (wired to Layer 2 stretch endpoints — disabled in v0, visible for demo)

---

## 4. Route: `/` (LoopList)

**Layout:** Dense table, full main-pane width.

**Columns:**
- `name` (loop_id short or assigned name, mono, 14px)
- `agent` (archetype badge — `solo` / `multi-agent` / `tool-heavy` / `rag-heavy`)
- `status` (status dot + label: `running` / `plateau` / `halted` / `error`)
- `baseline → best` (e.g. `0.47 → 0.68`, mono)
- `Δ` (delta, e.g. `+0.21`, green if positive, red if negative, mono)
- `layers` (accepted spine depth, e.g. `3`)
- `iters` (total iterations including rejected)
- `started` (relative — `3m ago`)
- `sparkline` (tiny SVG polyline of score-over-accepted-layers, ~80px wide)

**Row click:** navigate to `/loops/:id`.

**Filter chips** (above table): `all` / `running` / `halted` / `plateau`. Optional archetype chip.

**Empty state:** centered message + primary CTA ("No loops yet. Start your first →").

**API:** `GET /api/loops?limit=50&order=-started_at&status={filter}` (endpoint NEW — add to backend)

---

## 5. Route: `/new` (wizard)

**Layout:** centered form, max-width 640px, step indicator in header.

**Step 1 — Agent + Task:**
- Radio: `Pick reference agent` | `Paste code` | `Upload file` | `Describe task only (Layer 5 stretch)`
- If "Pick reference": dropdown with `humor`, `coder`, `rag`
- If "Paste code": textarea (mono, 300px h min)
- If "Upload": file picker
- If "Describe only": textarea for task description (Layer 5 chat-flow will replace)
- Task description: always-shown textarea (4 lines), auto-populated when reference agent picked
- Next button disabled until minimum valid input

**Step 2 — Eval Data:**
- If task matches known benchmark: "We found a match: HumanEval (20 samples). Use it?" → [Yes] [No, upload my own]
- Else / No: form with N=5 input rows, each = `{input: string, ideal_output: string (optional)}`. Plus "add row" button. Max 20.
- "Skip — use auto-generated examples" link (opens small warning modal: "synthetic examples may be unreliable; 3 seed examples recommended")

**Step 3 — Budget + Start:**
- Preset radio: `quick (5 iter / $1)` | `standard (20 / $5)` | `deep (100 / $25)` | `continuous (no caps)`
- Custom override toggle → reveals 3 numeric inputs (max_iter, max_cost_usd, max_wall_min)
- Review card: summary of agent + examples count + budget
- `Start loop` primary CTA — green, large

**Wizard submit:** `POST /api/loops` with full LoopConfig payload. Response includes `loop_id`. Navigate to `/loops/:loop_id`.

**State management:** `zustand` store holds wizard draft across steps. Persisted to `localStorage` so page refresh doesn't lose progress.

---

## 6. Route: `/loops/:loop_id` (LoopViewer)

**Layout:** tree center (~70% width), sticky right rail (~30%, min 320px).

```
┌───────────────────────────────────────┬────────────────────────┐
│                                       │ ─ EVENTS ─             │
│                                       │ ● iter 8 started       │
│           TREE VIZ                    │ ● v7 scored 0.65       │
│        (React Flow)                   │ ● v7 accepted (+0.15)  │
│                                       │ ─ CURRENT BEST ─       │
│                                       │ v7 · layer 3           │
│                                       │ score 0.65 (+0.15)     │
│                                       │ strategy: critic-insert│
│                                       │ target: coder          │
│                                       │ ─ PROPOSE STRATEGY ─   │
│                                       │ strategy [▼]           │
│                                       │ target   [▼]           │
│                                       │ [ submit directive ]   │
└───────────────────────────────────────┴────────────────────────┘
```

### 6.1 Tree viz

- **Library:** `@xyflow/react` (React Flow)
- **Orientation:** top-down. Root at top, accepted spine descends vertically, rejected siblings fan horizontally at same y-coord as their parent.
- **Node (140×52px):**
  ```
  ┌──────────────────────┐
  │ ● v7   critic-insert │
  │ +0.15        0.65    │
  └──────────────────────┘
  ```
  - Status dot color = accepted-green / rejected-red / regression-orange / user-purple / codegen-amber
  - Node id (mono), strategy name, delta (colored), absolute score
  - Border: accent color if this node is on accepted spine
  - Active highlight if node clicked (brighter border, subtle glow)
- **Edges:**
  - Accepted spine: thick (3px), bright accent-green
  - Rejected: thin (1px), muted (20% opacity)
  - Curved (bezier), not straight
- **Pan/zoom:** React Flow default controls (mouse wheel zoom, drag pan, fit-to-view button).
- **Auto-fit:** new nodes added → camera pans to keep current-best visible.

### 6.2 Right rail

Three stacked panels, fixed scroll-independent. Each panel has a small uppercase section label.

**EVENTS** (top, ~40% of rail height):
- Live-updating stream. Scrollable. Auto-scrolls to bottom unless user scrolled up.
- Each event = single line, mono:
  ```
  14:32:07 ● v7 scored 0.65 (+0.15)
  14:32:09 ● v7 accepted — layer 3
  ```
- Color by event kind (baseline_scored=gray, variant_accepted=green, variant_rejected=red, regression_detected=orange, etc.)
- Subscribed via `EventSource` to `/api/loops/{id}/events?since={lastSeq}`

**CURRENT BEST** (middle, ~30%):
- Version id, layer, score, delta-from-baseline
- Strategy that produced it
- Link: "view full diff" → opens node detail panel for this version

**PROPOSE STRATEGY** (bottom, ~30%):
- Strategy select (all 5 v0 strategies)
- Target block select (populated from current agent's blocks)
- Free-text rationale (optional, 2 lines)
- Submit → `POST /api/loops/{id}/directives` (Layer 2 stretch; v0 can stub with 501)

### 6.3 Node detail slide-in panel

Triggered when user clicks a tree node. 420px wide, slides from right, overlays the right rail. ESC or `×` dismisses.

**Panel content (scrollable):**

```
┌────────────────────────────────────┐
│ v7                             [×] │
│ ────────────────────────────────── │
│ STRATEGY  critic-insert            │
│ TARGET    coder                    │
│ LAYER     3                        │
│ SOURCE    auto                     │
│ ────────────────────────────────── │
│ DELTA     +0.15                    │
│ SCORE     0.65                     │
│ PER CRITERION                      │
│   correctness  0.72  ▲ 0.20        │
│   style        0.55  ▲ 0.05        │
│   efficiency   0.68  ▲ 0.08        │
│ ────────────────────────────────── │
│ RATIONALE                          │
│ critic-insert addresses 68% blame  │
│ on coder block...                  │
│ ────────────────────────────────── │
│ DIFF vs parent (v3)                │
│   + new block: critic_of_coder     │
│   + prompt: "You review code..."   │
│ ────────────────────────────────── │
│ [if rejected] FAILING EXAMPLES (3) │
│   — input:  "solve fizzbuzz"       │
│     output: "def f(n): ..."         │
│     issue:  off-by-one              │
│   ...                              │
│ ────────────────────────────────── │
│ [ Retry with tweak ]               │
│ (opens directive form pre-filled)  │
└────────────────────────────────────┘
```

- Accepted nodes: hide FAILING EXAMPLES
- Rejected nodes: show rollback reason + worst 3 failing examples
- Regression detected nodes: orange banner at top + reason

---

## 7. API contract (frontend ↔ backend)

All endpoints under `/api`. Backend base URL = configurable via env `VITE_API_BASE`, defaults to `http://localhost:8000`.

### 7.1 Existing Layer 2 endpoints (shipped)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/loops` | Create loop, returns `{loop_id}` |
| `GET` | `/api/loops/{id}/tree` | Full lineage tree (snapshot) |
| `GET` | `/api/loops/{id}/result` | Final result (404 if running, 200 if halted) |
| `GET` | `/api/loops/{id}/events?since=N&replay_only=1` | SSE stream of events |

### 7.2 New endpoints this layer requires (add to backend)

| Method | Path | Purpose | Priority |
|---|---|---|---|
| `GET` | `/api/loops?limit=N&order=-started_at&status=X` | List loops for `/` page | MUST-SHIP |
| `POST` | `/api/loops/{id}/start` | Kick off engine (async task) for a created loop | MUST-SHIP |
| `GET` | `/api/loops/{id}/nodes/{node_id}` | Full node detail with diff + failing traces | MUST-SHIP |
| `POST` | `/api/loops/{id}/directives` | User directive | STRETCH (Layer 2 stretch) |
| `POST` | `/api/loops/{id}/pause` | Pause running loop | STRETCH |
| `POST` | `/api/loops/{id}/resume` | Resume paused loop | STRETCH |
| `POST` | `/api/loops/{id}/halt` | Hard halt | STRETCH |
| `GET` | `/api/datasets/match?task=X` | Dataset-match suggestions for wizard step 2 | MUST-SHIP for wizard |
| `GET` | `/api/reference-agents` | List 3 built-in reference agents (humor/coder/rag) | MUST-SHIP for wizard |

### 7.3 TypeScript types (`src/lib/types.ts`)

Must mirror backend pydantic models exactly. Generated from backend OpenAPI schema OR hand-maintained.

```typescript
// Mirrors escalon.loop.config.AgentVersion
export interface AgentVersion {
  id: string;
  spec: AgentSpec;
  score: number;
  layer: number;
  arch_profile: Record<string, unknown> | null;
}

// Mirrors escalon.agents.base.AgentSpec
export interface AgentSpec {
  agent_id: string;
  archetype: "solo" | "multi-agent" | "tool-heavy" | "rag-heavy" | "hybrid";
  task_description: string;
  blocks: Block[];
  tools: string[];
  meta: Record<string, unknown>;
}

export interface Block {
  id: string;
  name: string;
  prompt: string;
  model: string;
  max_tokens: number;
  temperature: number;
  meta: Record<string, unknown>;
}

// Mirrors escalon.loop.lineage.LineageNode (tree endpoint response item)
export interface LineageNode {
  id: string;
  parent_id: string | null;
  score: number;
  delta_from_parent: number;
  strategy: string;          // empty for root
  target: string;            // empty for root
  rationale: string;
  source: "auto" | "user" | "root";
  failure_reason: string | null;
  accepted: boolean;
  layer: number;
  per_criterion_scores: Record<string, number>;
  diff_from_parent: Record<string, unknown>;
}

export interface LineageTree {
  loop_id: string;
  nodes: LineageNode[];
}

// Mirrors escalon.loop.events.Event
export interface LoopEvent {
  loop_id: string;
  sequence_id: number;
  ts: string;                // ISO8601
  kind: EventKind;
  data: Record<string, unknown>;
}

export type EventKind =
  | "baseline_scored"
  | "iteration_start"
  | "diagnosis_done"
  | "strategy_picked"
  | "variant_built"
  | "variant_build_failed"
  | "variant_scored"
  | "variant_accepted"
  | "variant_rejected"
  | "layer_advanced"
  | "user_directive"
  | "failure_logged"
  | "evaluator_degraded"
  | "regression_detected"
  | "loop_paused";

export interface Budget {
  max_iterations: number | null;
  max_cost_usd: number | null;
  max_wall_seconds: number | null;
  plateau_patience: number | null;
}

export interface LoopConfig {
  agent: AgentVersion;
  eval_batch: Array<Record<string, unknown>>;
  rubric: { criteria: Array<{ name: string; description: string; weight: number }> };
  strategy_library: string[];
  mode: "one_shot" | "continuous";
  budget: Budget;
  accept_threshold?: number;   // default 0.01
}

// List endpoint row shape
export interface LoopListEntry {
  id: string;
  name: string | null;           // user-assigned; falls back to id short
  agent_archetype: AgentSpec["archetype"];
  status: "running" | "plateau" | "halted" | "error";
  baseline_score: number;
  best_score: number;
  delta: number;
  layers: number;
  iters: number;
  started_at: string;
  halt_reason: string | null;
  score_by_layer: number[];      // for sparkline (just the accepted spine scores)
}
```

### 7.4 API client (`src/lib/api.ts`)

Thin wrapper over `fetch`. All functions return typed promises. No library magic.

```typescript
export const api = {
  listLoops: (params: { limit?: number; status?: string }) => ...,
  createLoop: (cfg: LoopConfig): Promise<{ loop_id: string }> => ...,
  startLoop: (id: string) => ...,
  getTree: (id: string): Promise<LineageTree> => ...,
  getNode: (id: string, nodeId: string): Promise<LineageNodeDetail> => ...,
  getResult: (id: string) => ...,
  pause: (id: string) => ...,
  resume: (id: string) => ...,
  halt: (id: string) => ...,
  submitDirective: (id: string, directive: UserDirective) => ...,
  listReferenceAgents: (): Promise<Array<{agent_id, archetype, task_description}>> => ...,
  matchDataset: (taskDescription: string) => ...,
};
```

### 7.5 SSE connection manager (`src/lib/sse.ts`)

- One active `EventSource` per open loop viewer
- Tracks `lastSequenceId` per loop in zustand
- On mount: open connection to `/api/loops/{id}/events?since={lastSeq}&replay_only=0`
- On disconnect: auto-reconnect with exponential backoff, resumes from `lastSequenceId`
- Exposes: `subscribe(loopId, handler)` → cleanup function

```typescript
export function useLoopEvents(
  loopId: string,
  onEvent: (event: LoopEvent) => void,
): void { ... }
```

---

## 8. State management (zustand)

```typescript
interface LoopStore {
  // Wizard draft (persisted to localStorage)
  wizardDraft: Partial<LoopConfig>;
  setWizardDraft: (patch: Partial<LoopConfig>) => void;
  clearWizardDraft: () => void;

  // Currently viewed loop
  activeLoopId: string | null;
  setActiveLoopId: (id: string | null) => void;

  // Selected node (for detail panel)
  selectedNodeId: string | null;
  setSelectedNodeId: (id: string | null) => void;

  // Per-loop event cursor (for SSE resume)
  eventCursors: Record<string, number>;
  setEventCursor: (loopId: string, seq: number) => void;
}
```

Everything else (tree nodes, events stream, current best) lives in react-query cache or component-local state.

---

## 9. Design system handoff

**Separate file (teammate + Claude Design produce):** `docs/superpowers/specs/design-system.md` — contains color palette, type scale, spacing tokens, component anti-patterns. Based on Modal (modal.com) scraped reference.

**Tokens this spec assumes will exist (expose as CSS vars):**

```css
:root {
  --color-bg: #0e0e0e;
  --color-surface: #161615;
  --color-surface-hover: #1d1d1c;
  --color-border: #262624;
  --color-text-primary: #f5f5f4;
  --color-text-secondary: #a3a3a0;
  --color-text-muted: #71717a;
  --color-accent: #7aff7a;           /* adjusted from Modal's green */
  --color-accent-fg: #0a0a0a;
  --color-status-accepted: #7aff7a;
  --color-status-rejected: #ff5c5c;
  --color-status-running: #ffa657;
  --color-status-user: #c57aff;
  --color-status-codegen: #ffa657;
  --color-regression: #ff9d42;

  --font-mono: "JetBrains Mono", ui-monospace, monospace;
  --font-sans: "Inter", ui-sans-serif, sans-serif;

  --text-h1: 32px/40px var(--font-mono);
  --text-h2: 18px/24px var(--font-mono);
  --text-body: 14px/20px var(--font-sans);
  --text-label: 11px/16px var(--font-mono);

  --space-xs: 4px;
  --space-sm: 8px;
  --space-md: 16px;
  --space-lg: 24px;
  --space-xl: 32px;
  --space-2xl: 48px;

  --sidebar-w: 240px;
  --header-h: 56px;
  --node-detail-w: 420px;
  --right-rail-min: 320px;
}
```

---

## 10. Responsive / accessibility (minimum for hackathon)

- **Desktop only.** No mobile responsiveness target. Min viewport width 1280px.
- **Keyboard:** ESC closes node detail panel; `n` keybind opens new-loop wizard; `/` focuses loop list filter.
- **A11y:** semantic HTML (nav, main, aside), ARIA labels on icon-only buttons. Not WCAG-audited for v0.

---

## 11. What's NOT in scope (deferred)

- Mobile / responsive
- Dark/light mode toggle (dark only for v0)
- Auth / multi-user (Layer 7)
- Wizard chat flow (Layer 5 — this layer's wizard is the structured form; Layer 5 later replaces step content with conversational AI)
- Codegen strategy UI details (orange status already wired; rendering custom code diffs = v1)
- Compare runs view (side-by-side two loops) — v1
- Export lineage as PNG / JSON — v1
- Real-time cost tick in header (cost updates after each iter via SSE — but ticking timer animation = v1)
- Internationalization

---

## 12. Risks + mitigations

| Risk | Severity | Mitigation |
|---|---|---|
| Backend missing `/api/loops` list endpoint | HIGH | Add to Layer 2 stretch backlog; wizard hardcodes 3 reference agents until shipped |
| SSE drops on backgrounded tab | MED | `EventSource` auto-reconnects; state resumes from `lastSequenceId` |
| React Flow performance with 100+ nodes | LOW | `@xyflow/react` handles 1000+ nodes; virtualize if needed |
| Claude Design ships generic-looking output | MED | `design-system.md` with Modal scrape + explicit anti-pattern checklist (enforced in review) |
| Teammate vs Claude Design handoff friction | HIGH | This spec provides exact TypeScript types + component names + file paths; teammate can paste into Claude Design verbatim |
| Pause/halt buttons without backend = broken UI | LOW | Mark disabled with tooltip "v1 feature" until Layer 2 stretch ships |
| Wizard Step 1 "Describe task only" path without Layer 5 | MED | Disable that radio option in v0; enable in Layer 5 ship |

---

## 13. Hackathon slice

**Must ship for judge demo:**
- Route `/loops/:id` with live tree + right rail + events stream
- Route `/` with loop table + sparkline
- Route `/new` 3-step wizard kicks off actual loop
- Status dots, accept-accept edge color animation when layer advances
- Node detail panel with strategy + rationale + failing examples
- Modal-aesthetic styling (teammate + Claude Design)
- Backend endpoints: list loops, start loop, get node detail

**Stretch (if time after hour 44 of hackathon):**
- Directive form wired end-to-end (Layer 2 stretch backend)
- Pause/resume/halt buttons functional
- Compare 2 runs side-by-side
- Export tree as PNG

**Cut for v1:**
- Layer 5 chat intake (wizard is structured form for v0)
- Codegen custom-block diff rendering
- Multi-loop dashboard (aggregate across many loops)
- Auth

---

## 14. Open questions

1. **Loop naming** — backend currently uses `loop_id` UUID. Frontend wants user-assigned name. Add optional `name` field to `POST /api/loops` payload + `loops` table.
2. **Sparkline data** — backend needs to expose `score_by_layer: number[]` per loop. Derivable from `lineage_nodes WHERE accepted=1 ORDER BY layer`. Add to `GET /api/loops` list response.
3. **Node detail failing traces** — `tracesof(agent)` in Layer 2 stores per-node traces; need endpoint `GET /api/loops/{id}/nodes/{node_id}` to expose top-3 worst traces for UI. Add to Layer 2 backend.
4. **Wizard Step 2 dataset matching** — who decides match? Simple keyword matcher backend → confirmed by user clicking "Yes use it." Backend endpoint `GET /api/datasets/match?task=X` returns candidates.
5. **Live-updating of list page** — does `/` poll every N seconds for in-progress loops, or also SSE? v0 decision: react-query refetchInterval: 5s only when any loop has status=running. Acceptable latency.
