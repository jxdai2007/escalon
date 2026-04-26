# Prompt for Claude Design — rework for backend integration

Copy everything below the line and send to Claude Design.

---

# Escalon rework — keep your visual design, wire to the real backend

Your previous handoff (`lahacks/project/escalon-app.html` + `app/*.jsx`) has great visual design, new pages, and a killer sim mode — we love it and want to keep **all of that**. But it's a standalone prototype that doesn't connect to our backend. Please rework it so the aesthetic and new pages stay, but everything else fits our real stack and API contract.

## What to KEEP (don't change)

- **Entire visual system** from `styles-cognition.css` — navy `#060a14` bg, blue `#6e88e8` accent, mint `#5ecfb1`, IBM Plex Sans + JetBrains Mono. Same tokens, same component classes (`sidebar`, `hero-strip`, `stat`, `toolbar`, `table`, `pill`, `viewer`, `viewer-rail`, `wizard-card`, `sim-panel`, etc.).
- **All 5 new pages**: RunSim (pipeline rail + judge panel + variant tournament + cost meter + winner card), Agents, Strategies, Rubrics, Runs.
- **ASCII hero, archetype glyphs, brand mark, tweaks panel.**
- **Custom SVG lineage tree** with node tooltips, running pulse animation, legend.
- **Inline components** the way you have them — no need to split NodeDetailPanel, EventLog, etc. into separate files.
- **Sim mode is 100% client-side** — leave it as a pure local simulation. Don't wire it to any API.

## What to CHANGE — stack must match the real app

Our repo is Vite + React 18 + TypeScript + react-router-dom + Tailwind v4 + @tanstack/react-query + zustand. Not CDN React + Babel standalone.

1. **Split the monolithic HTML into TSX modules** under `escalon-web/src/`:
   - `src/design-system/cognition.css` — port all of `styles-cognition.css` + `app.css` + `sim.css` + `readable.css` verbatim (no conversion to Tailwind — keep vanilla CSS classes). Delete the old `global.css` @theme block and `tokens.css`. Import `cognition.css` from `main.tsx`.
   - `src/components/` — Sidebar, Header (AppHeader), Sparkline, NodeCircle, LineageTree, Pill, Kbd, Toast, StatusDot, CubeC logo — all `.tsx`.
   - `src/routes/` — LoopList.tsx, LoopViewer.tsx, NewLoop.tsx, RunSim.tsx, Agents.tsx, Strategies.tsx, Rubrics.tsx, Runs.tsx.
   - `src/sim/` — `sim-engine.ts` (rewrite `runPipeline` async-generator in TS), `useSimulation.ts` hook.
   - `src/lib/escalon-data.ts` — port STRATEGY_CATALOG, FORBIDDEN_RULES, FALLBACK_PICKS, RUBRICS, REFERENCE_AGENTS, JUDGE_PANEL, PIPELINE_STEPS, RF_TAXONOMY as typed constants.

2. **Swap routing from `useStore().navigate()` → react-router-dom**:
   - `/` → LoopList
   - `/loops/:loopId` → LoopViewer
   - `/new` → NewLoop
   - `/sim` and `/sim/:agentId` → RunSim
   - `/agents` → Agents
   - `/strategies` → Strategies
   - `/rubrics` → Rubrics
   - `/runs` → Runs
   - Sidebar nav uses `<Link>` / `useNavigate()` instead of the store's `navigate`.
   - Current active route: use `useLocation().pathname` instead of `route.name`.

3. **Replace the mock StoreProvider with real data hooks** (keep only the pieces that are genuinely client-side):
   - Loop list data: `useQuery(['loops'], () => api.listLoops({limit: 50}))` with `refetchInterval: 5000`. **Delete the `setInterval` in StoreProvider that bumps `best` scores — that was fake.**
   - Tree data: `useQuery(['tree', loopId], () => api.getTree(loopId))` with `refetchInterval: 3000`.
   - Events: use `useLoopEvents(loopId, onEvent, sinceSeq)` hook from `src/lib/sse.ts` — real EventSource to `/api/loops/:id/events`.
   - Selected node + wizard draft + event cursors: **keep these in zustand** (`src/store/useLoopStore.ts`) — they're UI state, not server state.
   - Toast: keep client-side (useToast hook is fine).

4. **Use our real API client** in `src/lib/api.ts` for all non-sim pages. Available methods:
   ```ts
   api.listLoops({limit, status?}) → {loops: LoopListEntry[]}
   api.createLoop(cfg: LoopConfig) → {loop_id}
   api.startLoop(loopId)
   api.getTree(loopId) → {loop_id, nodes: LineageNode[]}
   api.getNode(loopId, nodeId) → NodeDetail
   api.getResult(loopId)
   api.pause(loopId) / api.resume(loopId) / api.halt(loopId)
   api.submitDirective(loopId, {kind, strategy?, target?, nl_instruction?})
   api.listReferenceAgents() → {agents: ReferenceAgent[]}
   api.matchDatasets(task) → {matches: DatasetMatch[]}
   ```

## Backend data shapes (match EXACTLY — in `src/lib/types.ts`)

```ts
LoopListEntry {
  id: string;
  name: string | null;
  agent_archetype: "solo" | "multi-agent" | "tool-heavy" | "rag-heavy" | "hybrid";
  status: "running" | "plateau" | "halted" | "error";
  baseline_score: number;          // NOT `baseline`
  best_score: number;              // NOT `best`
  delta: number;
  layers: number;
  iters: number;
  started_at: string;              // ISO — render with relTime() for "2m ago"
  halt_reason: string | null;
  score_by_layer: number[];        // NOT `spark` — use this for Sparkline
}

LineageNode {
  id: string;
  parent_id: string | null;        // NOT `parent`
  score: number;
  delta_from_parent: number;
  strategy: string;
  target: string;
  rationale: string;
  source: "auto" | "user" | "root";
  failure_reason: string | null;
  accepted: boolean;               // NOT `status` enum
  layer: number;
  per_criterion_scores: Record<string, number>;
  // NO x, y — compute layout client-side (group by layer, spread siblings)
}

LoopEvent {
  sequence_id: number;             // dedupe + resume cursor
  ts: string;                      // ISO timestamp — slice(11,19) for HH:MM:SS
  kind: EventKind;                 // NOT `type` — see enum below
  data: Record<string, unknown>;   // kind-specific payload
}

EventKind =
  | "baseline_scored" | "iteration_start" | "diagnosis_done"
  | "strategy_picked" | "variant_built" | "variant_build_failed"
  | "variant_scored" | "variant_accepted" | "variant_rejected"
  | "layer_advanced" | "user_directive" | "failure_logged"
  | "evaluator_degraded" | "regression_detected" | "loop_paused";
```

For the EventLog, map `kind` to the color/marker you currently derive from `type`.

## Strategy naming — use UNDERSCORES not dashes

Backend expects `prompt_rewrite`, `self_refine`, `critic_insert`, `context_compress`, `self_consistency`. Your UI labels can still render with dashes for readability, but the strings sent to `api.submitDirective({strategy: "prompt_rewrite", ...})` must use underscores. Define a single display-name map:

```ts
const STRATEGY_DISPLAY: Record<string, string> = {
  prompt_rewrite: "prompt-rewrite",
  critic_insert: "critic-insert",
  self_consistency: "self-consistency",
  self_refine: "self-refine",
  context_compress: "context-compress",
};
```

## Wizard fixes

- **Drop the "MCP endpoint" field** — our backend doesn't use MCP. Replace Step 1 source picker with: `reference` (dropdown of `api.listReferenceAgents()`), `paste code` (textarea), `describe only` (just task description).
- **Step 2 eval source**: call `api.matchDatasets(taskDescription)` on mount. If matches: show dataset cards. Else: show 5-row manual input form. Drop the "synthesize" option — not in backend v0.
- **Step 3 submit**: build a real `LoopConfig` (see `src/lib/types.ts`), call `api.createLoop(cfg)`, then `api.startLoop(loop_id)`, then `navigate(/loops/${loop_id})`.
- **Keep the budget sliders + summary card + "ready to run" code preview** — beautiful, just wire to real state.

## LoopViewer fixes

- Tree node coords: compute layout from `{layer, parent_id}` — group nodes by `layer`, position by `x = (sibling_index × 170) - (total_width / 2)`, `y = layer × 80`. Delete the hardcoded `x, y` in node data.
- Halt button → `api.halt(loopId)`.
- Pause button → `api.pause(loopId)` (note: backend returns 501 in v0, handle gracefully with toast).
- DirectiveForm submit → `api.submitDirective(loopId, {kind: "try_strategy", strategy, target, nl_instruction: rationale})`. Handle 501 gracefully.
- Event stream → `useLoopEvents` hook, not mock interval. Keep your event row styling.
- NodeDetailPanel: you inlined it as a tooltip — great, keep that. Add optional "view full details" CTA that opens a 420px slide-in (per original spec §6.3) showing `api.getNode(loopId, nodeId)` response (diff, worst_traces, per_criterion_scores).

## RunSim page — LEAVE AS IS

Sim is pure client-side. Keep `sim-engine.jsx` unchanged (port to TS). It simulates the SSE stream shape our real backend would emit — this is a demo asset, not a real pipeline call. Agent picker stays (humor/coder/rag). Just port to TSX and route it at `/sim`.

## Agents/Strategies/Rubrics/Runs pages

- `Agents`: use `REFERENCE_AGENTS` from `escalon-data.ts`. On click, navigate to `/sim/${agentId}` (client-side sim, not a real loop creation).
- `Strategies` + `Rubrics`: entirely static, render from `escalon-data.ts`. Keep as-is.
- `Runs`: change source from mock `loops` → `api.listLoops({limit: 100})`. Same table layout.

## Sidebar fixes

- Recent loops: `useQuery(['loops', 'sidebar'], () => api.listLoops({limit: 5}))`.
- Budget footer `$3.42 / $50` — pull from `useQuery(['result', activeLoopId])` when on a loop route, else leave blank.
- Nav items keep their icons/labels, swap click handlers to `<Link>`.

## Gotchas — don't repeat

- **No `setInterval` that mutates loop data.** Real scores come from the backend; `refetchInterval` polls for the update.
- **No `window.*` assignments for cross-file exports.** Use proper ES imports.
- **No `@babel/standalone` script tag.** Vite handles JSX.
- **No raw hex outside `cognition.css`.** All component styles reference CSS vars.
- **Don't wrap components in `.prototype` or use class components.** All functional.
- **SSE cleanup on unmount** — `useLoopEvents` already handles this; don't reimplement.

## Deliverable

A new `escalon-web/` ready to `npm install && npm run build`. TypeScript clean via `npx tsc --noEmit`. All non-sim flows hit real backend running at `http://localhost:8000/api/*` (vite proxy in `vite.config.ts` already set up).

**Test plan:**
1. `cd escalon-web && npm run build` → no errors
2. Start backend (`uv run uvicorn escalon.api.main:app --port 8000`)
3. `npm run dev` → open `http://localhost:5173`
4. Navigate `/` → list (empty state acceptable)
5. `/new` → walk wizard → creates real loop via backend → lands on `/loops/:id`
6. `/sim` → pick humor agent → click run → full pipeline animates client-side
7. `/strategies`, `/rubrics`, `/agents`, `/runs` all render from real data
8. No console errors (except known 501 on pause/directive — handled with toast)
9. Visual match to original prototype — screenshot side-by-side

Deliver as zip same as before. Thanks.
