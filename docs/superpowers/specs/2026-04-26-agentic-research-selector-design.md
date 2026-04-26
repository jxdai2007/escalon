# Agentic Research Selector — Design

**Status**: approved, ready for implementation plan
**Date**: 2026-04-26
**Scope**: replace the fixed 5-strategy selector with an always-on tool-using GPT-5.5 agent that can search papers, reflect on prior iters, synthesize compositions, and accumulate a proposal library across iterations

---

## Goal

Today's loop applies one of 5 hardcoded strategies (`prompt-rewrite`, `critic-insert`, `self-consistency`, `self-refine`, `context-compress`) per iteration. Discovery infrastructure exists (`src/escalon/loop/discover.py`) but is plateau-only and gated behind `ESCALON_DISCOVERY_ENABLED=0`. Discovered proposals are persisted but never injected back into the selector — they don't actually run.

This design replaces that with a tool-using agentic selector. Every iteration, GPT-5.5 has full discretion to:

- Use the existing strategy library
- Search papers / web / GitHub for new techniques
- Read its own prior lineage (variants, scores, traces, failure examples)
- Drill into council per-persona disagreement
- Compose new strategies from existing atomics and persist them to a library that compounds across iters
- Synthesize new approaches by combining what worked with what it just read

The full research trail is persisted as events so the existing `ResearchNotesRail` (already built in the redesigned viewer) renders live updates.

---

## Out of scope

- **Novel-code execution**: GPT-5.5 cannot write Python and have it executed. Compositions must reduce to chains of the existing 5 atomics with known hyperparameters. This guarantees export portability — any spec produced by the loop can be run by `escalon-agent` (npm) without code shipping. Novel-code is a follow-up plan.
- **Topology mutation**: blocks remain a flat list; no router blocks, no parallel branching beyond what `self-consistency` provides today. Follow-up plan.
- **MCP/skill expansion**: agent blocks don't yet declare tools. Follow-up plan.
- **Zip export bundle**: separate spec/plan.

---

## Architectural decisions

| # | Decision | Choice |
|---|---|---|
| Q1 | Selector autonomy level | **B** — tool-calling agent, bounded |
| Q2 | Step budget per iteration | **B** — 10 steps |
| Q3 | Synthesis mechanism | **B** — compose-only, novel-code deferred |
| Q4 | Tool surface area | **C** — search + reflection + composition memory |
| Q5 | `final_picks` JSON contract | **C** — picks + provenance (research_trace) |
| Q6 | Frontend treatment | **A** — swap production `RunViewer` to use redesigned components (`MetricsBoard`, `PipelineProgress`, `LineageTreeLive`, `EventTicker`, `ResearchNotesRail`) |
| Q7 | Council disagreement signal | **C** — bundled into diagnosis + dedicated drill-down tool |
| Q8 | Step budget exhausted | **B** — coerce one final pick with all tools except `final_picks` removed |
| Q9 | Missing search-API keys | **C** — startup warning + soft fallback (anonymous arXiv + anon GitHub still work) |

---

## Architecture

### Per-iter flow

```
engine.run_loop() (existing — unchanged)
  ├── diagnose_fn (existing) — Diagnosis with new council_disagreement field
  ├── meta_select_fn (REPLACED with agentic version)
  │     └── GPT-5.5 tool loop, max 10 tool calls
  │           ├── Available tools (variable per iter, see below)
  │           ├── Emits live events (discovery_*, strategy_proposed, selector_thought)
  │           └── Terminates when GPT-5.5 calls final_picks(...)
  ├── apply_strategy_fn (existing, handles atomic + composed via strategy_adapter.apply_composed)
  └── reflection_emitted (existing — end of iter summary)
```

The engine in `src/escalon/loop/engine.py` is **unchanged**. The selector's return type already accepts `list[StrategyPick] | StrategyPick | ComposedPick`. The only swap is the implementation of `real_meta_select_fn`.

### Subsystems

**1. Agentic selector** (`src/escalon/introspect/agentic_selector.py`, NEW)

Single async entry point: `async def agentic_select_strategies(...) -> SelectStrategiesResponse`. Runs the OpenAI tool-calling loop with `META_SELECTOR_MODEL` (currently `openrouter/openai/gpt-5.5` with reasoning_effort=high already wired).

**2. Proposal registry** (`src/escalon/loop/proposal_library.py`, NEW)

Per-loop in-memory dict + SQLite persistence. Keyed by `(loop_id, name)`. When GPT-5.5 calls `propose_composition`, the proposal is registered. Subsequent iters of the same loop can call `read_proposal_library()` and pick from it.

**3. Tool layer** (`src/escalon/introspect/agent_tools.py`, NEW)

Maps OpenAI tool definitions to existing `escalon.tools.*` functions. Handles key-presence detection at registration time and emits per-call events.

---

## Tool catalog

### Search tools (key-gated)

| Tool | Implementation | Key needed | Fallback |
|---|---|---|---|
| `web_search(query, n=3)` | `escalon.tools.web_search` (Brave) | `BRAVE_API_KEY` | Tool unregistered |
| `arxiv_search(query, n=5)` | `escalon.tools.arxiv_search` | none | Always available |
| `github_code_search(query, n=3)` | `escalon.tools.github_code_search` | `GITHUB_TOKEN` (optional) | Anon, 10/min |
| `fetch_url(url, max_chars=20000)` | `escalon.tools.fetch_url` | none | Always available |

Each search tool emits `discovery_finding` events for each result returned, matching the existing `DiscoveryFindingPayload` schema. The first call within an iter emits `discovery_started {query}`; the last in a chain emits `discovery_completed {n_findings}`. Frontend `ResearchNotesRail` already groups these into per-query `PaperCard` clusters.

### Reflection tools (always available)

| Tool | Returns |
|---|---|
| `read_lineage(version_id)` | spec_json, score, per_criterion scores, parent_id, last 3 failure traces with judge feedback |
| `read_council_breakdown(variant_id)` | per_persona_means, per_model_means, top-3 disagreement criteria, council confidence interval |
| `read_proposal_library()` | list of previously-discovered composed strategies for THIS loop, with name, plan, source_urls, prior pick history |

`read_lineage` and `read_council_breakdown` query existing tables (no new schema). `read_proposal_library` queries the new proposal table.

### Output tools (always available)

| Tool | Effect |
|---|---|
| `propose_composition(name, plan, source_urls?, rationale)` | Validates plan against atomic-only rule, registers in proposal library for THIS loop, emits `strategy_proposed` event. Idempotent on `name`. |
| `final_picks(picks: [{kind, ...}], research_trace)` | Terminates the tool loop. `picks` go to the engine. `research_trace` is persisted on the iteration record. |

### Validation rules for compositions

Every `plan` array element must satisfy:

- `move.strategy` ∈ `{"prompt-rewrite", "critic-insert", "self-consistency", "self-refine", "context-compress"}`
- `move.target` is a valid block id in the current `AgentSpec`
- `move.hyperparams`, if present, only contains keys from the runtime allowlist:
  - `max_iters` (int, ≤ 8)
  - `self_consistency_n` (int, ≤ 7)
  - `aggregator` ∈ `{"majority", "exact_match", "llm_vote"}`
  - `judge_model` (string, must parse as a valid `ModelSpec`)
  - `critic_prompt` (string, ≤ 2000 chars)
  - `new_prompt_directive` (string, ≤ 2000 chars)

Invalid plans return an error to GPT-5.5 (the tool returns `{error: "..."}` instead of success); the agent gets to retry. **No silent dropping** — validation errors surface to the agent so it can correct.

This rule guarantees every spec the loop produces is portable: `@escalon/agent` (npm) and the Python single-file export already understand all five atomics and all listed hyperparams.

---

## Step budget handling

- Each tool call = 1 step. `final_picks` does not count.
- Step counter resets each iteration.
- Default budget: **10**. Configurable via env `ESCALON_AGENTIC_STEP_BUDGET`.
- On step 10 with no `final_picks`:
  1. Inject system message: `"Step budget exhausted. Emit final_picks now with whatever you have. Partial research is OK."`
  2. Restrict tool list to `[final_picks]` only.
  3. One last completion request.
  4. If GPT-5.5 still doesn't call `final_picks`, fall through to the existing `_fallback_picks()` archetype defaults (current behavior).
- Emit `step_budget_exceeded` event so frontend can show a yellow indicator and we can tune the budget over time.

---

## Council disagreement in diagnosis

Existing `Diagnosis` model gets one new optional field:

```python
class Diagnosis(BaseModel):
    failure_modes: list[FailureMode]
    block_blame: list[BlockBlame]
    root_cause: str
    council_disagreement: CouncilDisagreement | None = None  # NEW
```

```python
class CouncilDisagreement(BaseModel):
    confidence_interval: tuple[float, float]  # 95% CI of variant score
    top_disagreements: list[CriterionDisagreement]  # up to 3
    summary: str  # short LLM-generated summary, e.g. "humor judges loved it (4.2), accuracy judges hated it (1.8)"

class CriterionDisagreement(BaseModel):
    criterion: str
    persona_split: dict[str, float]  # persona_name -> mean score
    delta: float  # max - min
```

This field is populated by `diagnose_fn` from existing council data. Computed once per iteration; cached on the diagnosis. GPT-5.5 sees `summary` in the diagnosis snippet given as context; it can call `read_council_breakdown(variant_id)` to drill in.

---

## Events emitted (all already in `lib/types.ts` `EventKind` union or trivial extensions)

| Event kind | When | Frontend rendering |
|---|---|---|
| `discovery_started {query, trigger: "agentic"}` | When GPT-5.5 first calls a search tool with a given query | Group header in `ResearchNotesRail` |
| `discovery_finding {DiscoveryFindingPayload}` | Per result returned by any search tool | `PaperCard` |
| `discovery_completed {query, n_findings}` | When the last result for a query returns | Marks group complete |
| `strategy_proposed {StrategyProposalPayload}` | When `propose_composition` is called | `ProposalCard` |
| `selector_thought {iter_n, step, content}` | (NEW) Captures the assistant message *content* (non-tool-call text) emitted between tool calls — GPT-5.5's narrative reasoning before its next action. Skipped when content is empty. | Rendered as a small inline italic note in `ResearchNotesRail` (new minor component, ~30 lines) |
| `step_budget_exceeded {iter_n, steps_used}` | When iter hits 10 steps without `final_picks` | Small yellow indicator |
| `reflection_emitted {ReflectionNotePayload}` | (existing) End of each iteration | `ReflectionCard` (existing) |

`selector_thought` is the one new event kind. Everything else exists. `EventKind` union in `lib/types.ts` and Python `Event` model both need it added.

---

## `final_picks` JSON contract

GPT-5.5 emits this to terminate. Decision Q5-C: picks + research_trace.

```json
{
  "picks": [
    {
      "kind": "atomic",
      "strategy": "self-consistency",
      "target": "block_0",
      "rationale": "open-ended creative task, sampling+vote stabilizes",
      "expected_gain": 0.05,
      "hyperparams": {"self_consistency_n": 5, "aggregator": "llm_vote"}
    },
    {
      "kind": "composed",
      "name": "verify_then_refine",
      "plan": [
        {"strategy": "self-refine", "target": "block_0",
         "hyperparams": {"max_iters": 2}},
        {"strategy": "critic-insert", "target": "block_0",
         "hyperparams": {"critic_prompt": "rate punchline 1-5; flag if <4"}}
      ],
      "rationale": "Inspired by chain-of-verification. Council split on humor/accuracy → verify before commit.",
      "source_urls": ["https://arxiv.org/abs/2310.04408"]
    }
  ],
  "research_trace": {
    "queries_run": ["chain of verification creative writing", "self-refine humor"],
    "papers_read": [
      {"url": "https://arxiv.org/abs/2310.04408", "key_insight": "verify-then-commit reduces hallucination"}
    ],
    "library_proposals_consulted": ["verify_then_refine"],
    "synthesis_reasoning": "Council split on humor (4.2) vs accuracy (1.8). Best variant from iter 2 used self-refine. Combining self-refine with a humor-specific critic from CoV paper..."
  }
}
```

`research_trace` is persisted to a new column on the iteration record (or as a `selector_research_trace` event); it does NOT need to render directly — the `discovery_*` events already populate the rail. It's there for audit, debugging, and the future zip-export bundle.

---

## Proposal library schema

New table `proposal_library`:

```sql
CREATE TABLE proposal_library (
  loop_id           TEXT NOT NULL,
  name              TEXT NOT NULL,
  description       TEXT,
  plan_json         TEXT NOT NULL,    -- list[{strategy, target, hyperparams}]
  source_urls_json  TEXT,             -- list[str]
  rationale         TEXT,
  created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  pick_count        INTEGER NOT NULL DEFAULT 0,    -- bumped each time it's picked
  win_count         INTEGER NOT NULL DEFAULT 0,    -- bumped each time picking it leads to ACCEPT
  PRIMARY KEY (loop_id, name)
);
```

Scope is **per-loop**. Future versions could promote high-win-rate proposals to global. Out of scope for v1.

`read_proposal_library()` returns:
```json
[
  {"name": "verify_then_refine", "description": "...", "plan": [...],
   "source_urls": [...], "pick_count": 3, "win_count": 2}
]
```

GPT-5.5 sees pick/win counts and can prefer high-performing prior proposals.

---

## Frontend production swap (Q6-A)

`escalon-web/src/routes/RunViewer.tsx` replaces:

| Old | New |
|---|---|
| `MetricsBanner` | `MetricsBoard` |
| `LiveCanvas` | `PipelineProgress` |
| `LineageTree` | `LineageTreeLive` |
| (event stream inside LiveCanvas) | `EventTicker` (in right rail alongside `ResearchNotesRail`) |
| `RubricRail` | (kept — orthogonal to research) |
| `ResearchNotesRail` | (already imported in production — unchanged) |

The redesigned components already exist (committed in `feat(viewer): wire RunViewerSim to use redesigned components`). The migration is mostly mechanical: replace imports, hand the same data props.

Sim route `/runs/sim/loop` is then redundant for layout work but kept for mock-event walkthroughs.

A new minor component `SelectorThoughtCard` (~30 lines) renders the new `selector_thought` events in `ResearchNotesRail`, sandwiched between reflections and proposals.

---

## Backend changes — file inventory

### New files

| File | Purpose | Approx LOC |
|---|---|---|
| `src/escalon/introspect/agentic_selector.py` | Tool-calling loop driver | ~250 |
| `src/escalon/introspect/agent_tools.py` | Tool definitions + dispatch | ~200 |
| `src/escalon/loop/proposal_library.py` | In-memory + SQLite proposal store | ~120 |
| `tests/introspect/test_agentic_selector.py` | Unit tests with mocked LLM | ~200 |
| `tests/introspect/test_agent_tools.py` | Tool dispatch + validation | ~150 |
| `tests/loop/test_proposal_library.py` | Library CRUD | ~80 |

### Modified files

| File | Change |
|---|---|
| `src/escalon/loop/real_pipeline.py:199-253` | Replace `real_meta_select_fn` body to call `agentic_select_strategies` |
| `src/escalon/loop/storage.py` | Add `proposal_library` table init + helpers |
| `src/escalon/api/models.py` | Add `CouncilDisagreement`, `CriterionDisagreement`; extend `Diagnosis` |
| `src/escalon/eval/diagnose.py` | Compute and attach `council_disagreement` to Diagnosis output |
| `src/escalon/loop/events.py` | Add `selector_thought`, `step_budget_exceeded` event kinds |
| `escalon-web/src/lib/types.ts` | Add new event kinds to `EventKind` union; add `SelectorThoughtPayload` |
| `escalon-web/src/routes/RunViewer.tsx` | Swap to redesigned components |
| `escalon-web/src/components/viewer/ResearchNotesRail.tsx` | Render new `SelectorThoughtCard` between reflections and proposals |
| `escalon-web/src/components/viewer/research/SelectorThoughtCard.tsx` | NEW — ~30 lines |

---

## Configuration

New env vars:

| Var | Default | Purpose |
|---|---|---|
| `ESCALON_AGENTIC_STEP_BUDGET` | `10` | Max tool calls per iter |
| `ESCALON_AGENTIC_ENABLED` | `1` | Master switch. `0` falls back to current `select_strategies` |

Existing `ESCALON_DISCOVERY_ENABLED` becomes obsolete (always-on discovery is the new default). Plateau-only discovery code path can stay for now; deprecation in a follow-up.

---

## Cost envelope

Estimated per-iter cost with new selector at default settings:

- 1 GPT-5.5 system-prompt + diagnosis call (~3000 tok in, ~1000 tok out) = $0.05
- 5-9 tool calls (search + read), avg ~1500 tok in, ~500 tok out each = $0.10-0.20
- 1 final compose call = $0.05

Per iter ceiling: **~$0.30 typical, $0.50 worst case** (vs $0.05-0.15 with the fixed selector).

For a typical 4-iter optimize loop on humor agent: **~$1.50-2.50** vs ~$0.50 today. The cost trade is intended — autonomous research has real value.

Hard cap retained: `ESCALON_MAX_TOTAL_USD_PER_LOOP=4.0` (current default). Cost meter halts the loop if exceeded mid-iter.

---

## Telemetry

Per iter, persist in DB:

- `selector_research_trace_json` (the `research_trace` from `final_picks`)
- `selector_steps_used` (1-10)
- `selector_tools_called` (count per tool name — for usage analytics)
- `selector_picks_kind_breakdown` (atomic vs composed)

Used for tuning step budget, deciding which tools to keep/cut, and showing in `metadata.json` of the future zip export.

---

## Risks

1. **GPT-5.5 reasoning truncation** — already a known issue (we bumped `max_tokens` 1500→8000 in the existing selector). The agentic loop's intermediate calls will need similar tuning. Mitigation: monitor `step_budget_exceeded` rate; tune individual tool max_tokens if a specific tool keeps timing out.

2. **Tool call hallucination** — GPT-5.5 invents fake URLs or fake findings. Mitigation: every URL passed to `fetch_url` is validated to be in the response from a previous search call, OR is on a small allowlist (arxiv.org, scholar.google.com, etc).

3. **Loop convergence** — GPT-5.5 keeps proposing similar compositions, no real progress. Mitigation: existing `lineage.has_canonical(v)` already detects duplicate specs and rejects them. Plus the engine's existing plateau-counter still works.

4. **Cost explosion** — if step budget is too high or model retries bug out. Mitigation: hard cap on `ESCALON_MAX_TOTAL_USD_PER_LOOP` already enforced by the cost meter.

5. **Test brittleness** — agentic loops are hard to test. Mitigation: unit tests use a mocked LLM that returns deterministic tool-call sequences. End-to-end smoke tests use a single LLM call but assert structural properties (events emitted, proposals registered, validation rules upheld), not specific content.

---

## Success criteria

1. Default-enabled. Running an optimize loop today fires the agentic selector automatically.
2. Per-iter cost stays under $0.50 typical for 4-task humor loops.
3. `discovery_finding`, `strategy_proposed`, `reflection_emitted` events appear in `ResearchNotesRail` during a real run on `localhost:5173/runs/{loop_id}`.
4. Compositions registered in iter 1 are visible to iter 2's selector (proven by `read_proposal_library()` returning them and GPT-5.5 picking them).
5. Validation prevents non-portable specs — every spec produced by an optimize loop runs cleanly under `npx @escalon/agent <spec.json>`.
6. With no `BRAVE_API_KEY`, the loop still runs and arxiv_search still works. Startup logs a warning naming the missing key.
7. All existing pytest suites pass. New agentic selector tests pass.

---

## Follow-up plans (separate specs)

1. **Zip export bundle** — README + INSTALL_LLM.md + spec.json + agent.py + run scripts + MCP snippet, all in one downloadable zip with explicit LLM-targeted install instructions.
2. **Novel-code execution** — sandbox-run GPT-5.5-authored strategies via E2B; persist them as registered strategies; bundle them into export.
3. **Topology mutation** — new strategy types that mutate `AgentSpec.blocks` structure (router, parallel branches).
4. **MCP/skill expansion** — agent blocks declare tools; runtime registry pulls them from MCP servers.
5. **Cross-loop proposal promotion** — high-win-rate compositions from one loop become globally available to others.
