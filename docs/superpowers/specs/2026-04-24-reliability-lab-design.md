# Reliability Lab — Design Spec

**Date:** 2026-04-24
**Status:** Draft (pending user review)
**Author:** Brainstorming session, jollenshoulddai

## Summary

Reframe escalon from "agent-improvement loop" to **agent reliability lab**: bake-off (compare models on user's tasks) + loop (evolve a chosen model) + council (cheap-model judging) sharing one unified eval lane. Phase 0 unifies the eval interface. Phase 1 ships the demo trio. Phase 2 adds quality layers post-demo.

Project codename is unresolved. Spec uses "reliability lab" as working title.

## Problem

Today escalon evaluates one agent at a time, on one task batch, with one rubric, scored by one LLM-judge. Three concrete gaps:

1. **No model comparison.** Engineers cannot answer "which model is best for which part of my workflow?" Generic benchmarks (SWE-bench, HumanEval) don't reflect a specific codebase.
2. **No unified evaluator interface.** `eval_fn` is a closure inside `build_real_pipeline`; `JudgePanel` and `tournament` exist but are not wired into scoring; new evaluators (council, property tests) cannot be added without ad-hoc branching.
3. **Per-task eval not supported.** One rubric is applied flatly across the whole `eval_batch`. Bake-off needs per-task rubrics and per-(model,task) scores.

## Goals

- Introduce a `Evaluator` protocol so evaluators stack/swap without engine surgery.
- Ship a **bake-off** product: one-shot N models × M tasks → matrix recommendation.
- Ship a **council** evaluator: 30+ cheap LLMs × personas as a low-variance scorer (Karpathy `llm-council` pattern, scaled cheap, used for eval scoring not Q&A).
- Add **codebase-driven task discovery**: escalon reads a repo and proposes candidate tasks plus auto-generated rubrics.
- Expose **pipeline model config** in the wizard: user picks executor / judge / mutator from OpenRouter.
- Preserve existing loop behavior: lineage / wizard / halt mechanics keep working.

## Non-goals (this spec)

- Hypothesis property-test evaluator (Phase 2).
- Spec-inference UI surface — engine already exists in `rubric.py:317-387`, just needs wizard wiring (Phase 2).
- Call-graph severity on lineage nodes (Phase 2).
- Cluster-based task categorization on the matrix view (v1.1; flat task list for v1).
- Multi-frontier bake-off with per-cell evolution (v2; bake-off is one-shot, no mutation).
- File upload / private repos / branch picker (v1.1; HTTPS public-repo URL only for v1).
- Council Stage 2 (peer review) and Stage 3 (chairman synthesis) (v1.1; Stage 1 only for v1).

## Architecture

```
                ┌──────────────────────────────────┐
                │   Shared eval lane               │
                │   • base.py        (NEW protocol)│
                │   • rubric.py      (existing)    │
                │   • council.py     (NEW)         │
                │   • code_exec.py   (existing)    │
                │   • judge_panel.py (existing)    │
                └──────────────────────────────────┘
                  ▲                       ▲
                  │                       │
       ┌──────────┴────────┐   ┌──────────┴────────────┐
       │ Loop (existing)   │   │ Bake-off (NEW)         │
       │ • evolve agent    │   │ • compare models       │
       │ • lineage tree    │   │ • task discovery       │
       │ • mutation        │   │ • matrix view          │
       └───────────────────┘   └────────────────────────┘
```

Two products coexist. Both call evaluators via the shared protocol. Loop wraps eval in a mutation feedback step. Bake-off runs eval once per (model, task) cell with no mutation.

---

## Phase 0 — Evaluator protocol (prerequisite)

Without this, council and bake-off both hardcode against rubric shape and the codebase rots.

### Files

- `src/escalon/eval/base.py` (NEW)
- `src/escalon/eval/rubric.py` (modify — add `RubricEvaluator(Evaluator)` shim around existing functions)
- `src/escalon/loop/real_pipeline.py` (modify — replace `eval_fn` closure with an `Evaluator` instance)
- `src/escalon/loop/engine.py` (modify — call `evaluator.score(...)` per trace and merge metadata)
- `src/escalon/loop/lineage.py` (modify — add `eval_metadata: dict = {}` to `LineageNode`)
- `src/escalon/loop/config.py` (modify — `LoopConfig.evaluator: str | dict` with default `"rubric"`)

### New types

```python
# src/escalon/eval/base.py
from typing import Any, Protocol
from pydantic import BaseModel
from escalon.loop.canonical import Trace
from escalon.api.models import Rubric


class EvaluatorResult(BaseModel):
    score: float                        # normalized [0, 1]
    per_criterion: dict[str, float]     # rubric dim → score
    metadata: dict[str, Any] = {}       # tool-specific (council distribution, cex count, …)
    cost_usd: float = 0.0
    latency_ms: int = 0


class Evaluator(Protocol):
    name: str

    async def score(
        self,
        trace: Trace,
        rubric: Rubric,
        ideal_output: str | None = None,
    ) -> EvaluatorResult: ...


class StackedEvaluator:
    """Weighted combination of multiple evaluators. Final score = weighted mean."""
    name = "stacked"

    def __init__(self, members: list[tuple[Evaluator, float]]):
        self.members = members  # (evaluator, weight) tuples

    async def score(self, trace, rubric, ideal_output=None) -> EvaluatorResult:
        ...
```

### Lineage data model change

Add a single field to `LineageNode` so evaluator-specific metadata (e.g. council distribution) can flow to the UI without polluting `per_criterion_scores`:

```python
class LineageNode(BaseModel):
    ...
    eval_metadata: dict = Field(default_factory=dict)
```

Storage: SQLite column `eval_metadata TEXT` (JSON-serialized). Additive; no migration of existing rows needed (default `{}`).

### Engine integration

```python
# src/escalon/loop/engine.py — sketch
result = await evaluator.score(trace, rubric, ideal_output)
score_v = result.score
per_criterion = result.per_criterion
eval_metadata = result.metadata
lineage.add(..., per_criterion=per_criterion, eval_metadata=eval_metadata)
```

### Behavior preservation

- Existing rubric eval keeps working unchanged via `RubricEvaluator` wrap.
- Loop default = `RubricEvaluator` (no behavior change for users who do not opt in).
- New evaluators slot in via config without touching the engine.

### Acceptance

- Existing tests pass without modification.
- New unit test: stacking 2 evaluators returns weighted mean score.
- `engine.py` calls `evaluator.score()` instead of bare `eval_fn`.
- `LoopConfig` accepts `evaluator: str` (e.g. `"rubric"`, `"council"`) or `evaluator: dict` (for stacked configs).
- `LineageNode.eval_metadata` round-trips through storage.

---

## Phase 1 — Demo trio

### 1. Pipeline model config

Today executor / judge / mutator models are hardcoded inside `real_pipeline.py`. Surface them to the wizard.

**Files**

- `src/escalon/loop/config.py` — extend `LoopConfig` with a `models: PipelineModels` block.
- `src/escalon/api/models.py` — add `PipelineModels(executor: str, judge: str, mutator: str)`.
- `src/escalon/loop/real_pipeline.py` — read from `cfg.models` instead of constants.
- `src/escalon/api/routes.py` — `GET /api/openrouter/models` (proxied catalog, cached).
- `escalon-web/src/components/wizard/Step1Agent.tsx` — add model picker UI (3 dropdowns with search).
- `escalon-web/src/lib/openrouter.ts` (NEW) — fetch and type the catalog.

**Defaults** (preserve current behavior)

The current hardcoded model values in `real_pipeline.py` become the defaults for `PipelineModels.executor`, `PipelineModels.judge`, and `PipelineModels.mutator` respectively. To be confirmed during implementation by reading the constants. No behavior change for users who keep defaults.

**Acceptance**

- Wizard shows 3 dropdowns populated from OpenRouter catalog.
- Selected models flow through `LoopConfig` and reach `real_pipeline`.
- Existing default behavior preserved when user accepts defaults.
- Catalog is cached server-side ≥ 1 hour to avoid hammering OpenRouter.

### 2. Council evaluator

`src/escalon/eval/council.py` — Karpathy `llm-council` pattern, scaled to 30 cheap-model seats (10 model families × 3 personas), Stage 1 only for v1.

**New module sketch**

```python
# src/escalon/eval/council.py
DEFAULT_ROSTER = [   # 10 cheap families on OpenRouter — diverse providers
    "deepseek/deepseek-chat",
    "moonshotai/kimi-k2",
    "z-ai/glm-4.5-air",
    "qwen/qwen3-7b-instruct",
    "google/gemini-flash-1.5-8b",
    "mistralai/ministral-3b",
    "meta-llama/llama-3.3-70b-instruct",
    "anthropic/claude-haiku",
    "openai/gpt-4o-mini",
    "01-ai/yi-1.5-9b",
]


class CouncilConfig(BaseModel):
    roster: list[str] = DEFAULT_ROSTER
    personas_per_model: int = 3        # 10 × 3 = 30 seats
    seats: int | None = None           # explicit total override (caps at len(roster) × len(personas))
    quorum_threshold: float = 0.7      # tolerate up to 30% drops
    concurrency: int = 12              # async pool cap
    seed: int = 0                      # reproducibility
    max_cost_usd: float = 0.10         # per-trace hard cap


class CouncilEvaluator:
    name = "council"

    def __init__(self, config: CouncilConfig, openrouter_client):
        self.config = config
        self.client = openrouter_client
        self.personas = load_personas()  # from eval/personas.yaml

    async def score(self, trace, rubric, ideal_output=None) -> EvaluatorResult:
        # 1. compute (model, persona) seat assignment from seed (deterministic)
        # 2. async pool: concurrency-limited parallel scoring
        # 3. tolerate failures via quorum threshold
        # 4. aggregate: mean / median / std / p10 / p90
        # 5. return EvaluatorResult with full distribution in metadata
        ...
```

**Persona library** — `src/escalon/eval/personas.yaml` (NEW). v1 ships ~15 well-tested archetypes; library can grow to 30+ later. With `personas_per_model = 3` and `len(roster) = 10`, only 3 personas per model are sampled per call, so 15 in the library is enough to give variety while keeping prompt quality high. Sketch:

```yaml
- name: skeptical_engineer
  system: "You are a senior engineer who has been burned by hype. Score conservatively…"
- name: domain_expert
  system: "You have deep domain expertise. Penalize technically incorrect details…"
- name: user_advocate
- name: ruthless_critic
- name: novice_user
- name: competitor_analyst
- name: ethics_reviewer
- name: performance_hawk
- name: edge_case_hunter
- name: enterprise_buyer
- name: startup_pm
- name: academic_reviewer
- name: security_auditor
- name: ux_purist
- name: ship_now_pragmatist
# … ~15 more
```

**Result metadata**

```json
{
  "council": {
    "n_returned": 47,
    "n_intended": 50,
    "mean": 0.72,
    "median": 0.75,
    "std": 0.11,
    "p10": 0.55, "p90": 0.85,
    "consensus": true,
    "outliers": [
      {"seat": "deepseek/skeptical_engineer", "score": 0.30, "justification": "…"}
    ],
    "per_model_means": {"deepseek/deepseek-chat": 0.71, "kimi-k2": 0.74, "…": 0.0},
    "per_persona_means": {"skeptical_engineer": 0.65, "domain_expert": 0.78},
    "seats": [{"model": "…", "persona": "…", "score": 0.72, "justification": "…"}]
  }
}
```

**Failure handling.** Tolerate up to 30% drops (rate limits, timeouts, content filters). Quorum < 70% returned → `EvaluatorResult` with `score = NaN` and `metadata.quorum_failed = True`. Engine treats as eval failure (skip, no lineage entry).

**Cost guard.** Pre-flight estimate via `estimate-cost` endpoint. Hard cap default $0.10 per `score()` call (configurable in `CouncilConfig.max_cost_usd`).

**Demo viz.** `NodeDetailPanel.tsx` renders a distribution histogram (30-50 score bars + median line + outlier callouts) when `eval_metadata.council` is present.

**Files**

- `src/escalon/eval/council.py` (NEW)
- `src/escalon/eval/personas.yaml` (NEW)
- `src/escalon/eval/openrouter_client.py` (NEW — async OpenRouter wrapper with retry/jitter and per-model rate-limit awareness)
- `escalon-web/src/components/CouncilHistogram.tsx` (NEW)
- `escalon-web/src/components/NodeDetailPanel.tsx` (modify — render histogram if `eval_metadata.council` present)

**Dependencies**

- `httpx[http2]` (likely already present; confirm in `pyproject.toml`)
- `pyyaml` for persona library load
- No new frontend deps; histogram is hand-rolled SVG

**Acceptance**

- 30 seats evaluated in ≤ 15 seconds parallel wall-time at default concurrency.
- Quorum drops to ≥ 70% returned before failure.
- Histogram renders 30-50 bars + outlier markers + median line in `NodeDetailPanel`.
- Cost stays ≤ $0.05/trace at default config.
- Reproducible: same seed → same (model, persona) seat list and score order.

### 3. Bake-off subsystem

New product: one-shot multi-model multi-task comparison driven by codebase exploration.

**Package**: `src/escalon/bakeoff/` (NEW)

```
src/escalon/bakeoff/
├── __init__.py
├── config.py        # BakeoffConfig, BakeoffTask, BakeoffResult
├── explorer.py      # codebase scan → file shortlist
├── proposer.py      # files → task candidates (LLM call) + auto ideal outputs
├── runner.py        # one-shot N×M execution
├── storage.py       # SQLite tables: bakeoffs, bakeoff_tasks, bakeoff_results
└── api.py           # FastAPI router (mounted at /api/bakeoffs)
```

**Data model**

```python
class BakeoffTask(BaseModel):
    id: str
    title: str
    task_type: str                        # "refactor" | "test_writing" | "docgen" | "bugfix" | "explain" | …
    input: str                            # full prompt + relevant code snippets inline
    ideal_output: str | None
    ideal_output_source: Literal["user", "llm"]
    rubric: Rubric                        # auto-generated per task via existing engine
    source_files: list[str]


class BakeoffResult(BaseModel):
    bakeoff_id: str
    task_id: str
    model: str                            # OpenRouter slug
    score: float
    per_criterion: dict[str, float]
    cost_usd: float
    latency_ms: int
    output: str                           # model's actual output, truncated to 8KB for storage
    eval_metadata: dict                   # mirrors EvaluatorResult.metadata


class Bakeoff(BaseModel):
    id: str
    created_at: datetime
    repo_url: str | None
    repo_path: str | None
    models: list[str]                     # picked from OpenRouter catalog
    evaluator: str | dict                 # "rubric" | "council" | stacked config
    tasks: list[BakeoffTask] = []
    status: Literal["proposing", "ready", "running", "complete", "halted", "error"]
    progress: dict                        # {"completed": 47, "total": 150, "errored": 2}
```

**Flow**

1. User creates a bake-off: provides `repo_url` + picks N models + picks evaluator config. Server returns `id`, status starts at `"proposing"`.
2. `explorer.py` clones (or reads, if local path) the repo → heuristic file shortlist (entry points, top-level modules, recently changed, README signals) → LLM call picks final K=10 "interesting" files.
3. `proposer.py` reads K files → single LLM call generates ~30 candidate tasks → returns `BakeoffTask[]` with inputs and LLM-generated ideal outputs (`source="llm"`). Status → `"ready"`.
4. UI presents proposed tasks; user accepts / edits / rejects each. User can override `ideal_output` per task (sets `source="user"`).
5. Per accepted task, `generate_rubric_from_task()` (existing in `rubric.py:317`) creates the rubric. Auto-call on commit.
6. User commits via `POST /api/bakeoffs/:id/run`. Status → `"running"`.
7. `runner.py` executes N × M cells: for each (model, task) pair → run model on `task.input` via OpenRouter → produce `Trace` → call `evaluator.score(trace, task.rubric, task.ideal_output)` → store `BakeoffResult`.
8. SSE events stream cell completions to the frontend.
9. Status → `"complete"`. Matrix view renders.

**Storage** (SQLite, additive to existing DB)

```sql
CREATE TABLE IF NOT EXISTS bakeoffs (
    id TEXT PRIMARY KEY,
    repo_url TEXT,
    repo_path TEXT,
    models TEXT NOT NULL,         -- JSON
    evaluator TEXT NOT NULL,      -- JSON (string or dict)
    status TEXT NOT NULL,
    progress TEXT,                 -- JSON
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS bakeoff_tasks (
    id TEXT PRIMARY KEY,
    bakeoff_id TEXT NOT NULL REFERENCES bakeoffs(id),
    title TEXT NOT NULL,
    task_type TEXT NOT NULL,
    input TEXT NOT NULL,
    ideal_output TEXT,
    ideal_output_source TEXT NOT NULL,
    rubric TEXT NOT NULL,         -- JSON
    source_files TEXT NOT NULL,   -- JSON
    accepted INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS bakeoff_results (
    id TEXT PRIMARY KEY,
    bakeoff_id TEXT NOT NULL REFERENCES bakeoffs(id),
    task_id TEXT NOT NULL REFERENCES bakeoff_tasks(id),
    model TEXT NOT NULL,
    score REAL NOT NULL,
    per_criterion TEXT NOT NULL,  -- JSON
    cost_usd REAL NOT NULL,
    latency_ms INTEGER NOT NULL,
    output TEXT NOT NULL,
    eval_metadata TEXT NOT NULL,  -- JSON
    completed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bakeoff_results_lookup
    ON bakeoff_results(bakeoff_id, task_id, model);
```

**API endpoints**

```
POST   /api/bakeoffs                    # create; body: repo_url, models, evaluator. Returns id, status="proposing".
GET    /api/bakeoffs/:id                # poll status + tasks (when status="ready" tasks ready for review)
PATCH  /api/bakeoffs/:id/tasks          # body: list of {id, accepted, ideal_output?}; user edits/accepts/rejects
POST   /api/bakeoffs/:id/run            # commit + start runner (after task review)
GET    /api/bakeoffs/:id/matrix         # results matrix (full denormalized)
GET    /api/bakeoffs/:id/cell?task_id=X&model=Y    # single cell detail (output + metadata)
POST   /api/bakeoffs/:id/halt           # cancel running bake-off
GET    /api/bakeoffs                    # list all bake-offs (paginated)
GET    /api/bakeoffs/:id/events         # SSE stream of cell completions
```

**Codebase intake** (v1)

- Primary: `repo_url` (HTTPS git URL, public repos only). Server clones to ephemeral directory under `runs/bakeoff/<id>/`.
- Fallback: `repo_path` (local absolute path; dev mode only; gated by env var `ESCALON_ALLOW_LOCAL_BAKEOFF=1`).
- Out of scope v1: file upload, private repos with auth, branch picker.
- Repo size cap: 100 MB clone. Reject larger repos with explicit error.

**Explorer heuristic** (file shortlist before LLM pick)

- Filter to code files: `.py .ts .tsx .js .jsx .go .rs .java .cpp .c .rb .swift .kt`.
- Rank by: file size in 5KB-100KB sweet spot, in `src/` or root, mentioned in README, recently modified (git log if available).
- Top 50 candidates → single LLM call (Sonnet) picks final K=10 to read fully.
- Configurable: `K` defaults 10, max 20.

**Proposer**

- Single LLM call (Sonnet) reads K files in full → emits 30 task candidates as JSON.
- Each: `{title, task_type, input (prompt + code snippets inline), ideal_output, source_files}`.
- LLM-generated ideal outputs flagged in UI (`source="llm"`); user can override.
- Default 30 tasks; max 100; configurable via `BakeoffConfig.max_tasks`.

**Runner**

- Async pool: concurrency = `min(len(models) × len(tasks), 16)`.
- Per cell: invoke OpenRouter with `task.input` → `Trace` → `evaluator.score(trace, task.rubric, task.ideal_output)` → result row.
- Failure: log + skip cell, continue. Halt-respecting (poll `bakeoffs.status`).
- Progress: SSE events as cells complete (`bakeoff_cell_done`); also update `bakeoffs.progress`. Bake-off SSE is a separate channel from the existing loop SSE (`/api/bakeoffs/:id/events`); event kinds live in a bake-off-specific enum and do not need to be added to the loop's `EVENT_KINDS` frozenset in `loop/events.py`.
- Each cell timeout: 60 seconds. Total bake-off wall cap: 30 minutes.

**Frontend**

- New routes: `/bakeoff/new` (intake wizard) and `/bakeoff/:id` (matrix view).
- `BakeoffWizard.tsx` (NEW) — 4 steps:
  1. Repo + models (URL input, model multi-select from OpenRouter catalog).
  2. Task review (proposed tasks list, accept/reject/edit, override ideal output). This step blocks until the proposer returns (`status="ready"`); UI shows a progress indicator while `status="proposing"`.
  3. Evaluator config (rubric / council / stacked).
  4. Confirm + cost estimate.
- `BakeoffMatrix.tsx` (NEW) — N×M grid:
  - v1: rows = models, columns = flat task list (one column per task).
  - v1.1: columns may be grouped by `task_type` clustering (deferred).
  - Cells colored by score, secondary cost overlay.
  - Sort controls: by score, by cost, by score-per-$.
  - Recommendation banner: "For task type X, model Y wins by Z%."
- `BakeoffCellDetail.tsx` (NEW) — drill-in modal showing:
  - Model output (truncated, expandable).
  - Council distribution histogram if applicable.
  - Per-criterion bars.
  - Side-by-side with `ideal_output`.

**Cost guard**

- Pre-flight estimate endpoint: `models × tasks × estimated_eval_cost`.
- Default cap: 10 models × 50 tasks × $0.05/eval = $25 per bake-off; halt if exceeded.
- Configurable in wizard step 4 (confirm).

**Acceptance**

- Repo URL → 30 tasks proposed in ≤ 60 seconds.
- User can edit task list (accept / reject / edit ideal output) before commit.
- 5 models × 30 tasks bake-off finishes ≤ 5 minutes wall (council eval at default config).
- Matrix view sorts by score, cost, score-per-$.
- Cells show score + cost; click → trace + council histogram + ideal-vs-output comparison.
- Halt cancels in-flight cells within 5 seconds.
- Cost pre-flight blocks runs over hard cap.

### 4. 6-dim rubric preset

Drop-in template alongside auto-generation. Tiny.

**Files**

- `src/escalon/eval/rubric.py` — add constant `RUBRIC_PRESET_6DIM` with 6 `RubricCriterion`: Impact, Depth, Usability, Creativity, Demo-Ceiling, Feasibility (each 1.0 weight by default).
- `escalon-web/src/components/wizard/Step1Agent.tsx` — replace single-criterion stub with picker:
  - "Auto-generate from task description" (default; existing engine)
  - "6-dim preset (Impact / Depth / Usability / Creativity / Demo / Feasibility)"
  - "Custom" (deferred to Phase 2 wizard step)

**Acceptance**

- Step 1 wizard offers 3-way picker.
- Selecting "6-dim preset" populates `wizardDraft.rubric` with the 6 criteria.
- Existing auto-generation path unchanged.

---

## Phase 2 — Quality layers (post-demo)

### 5. Hypothesis property-test evaluator

- New: `src/escalon/eval/property_test.py` (`PropertyTestEvaluator`).
- Adds `hypothesis` to `pyproject.toml` deps.
- Calls `code_exec` under the hood; runs property tests against `trace.output`.
- Score = `invariants_preserved / invariants_total`; counterexamples in metadata.
- Stacks with council via `StackedEvaluator`.

### 6. Spec-inference wizard surface (Step 2.5)

- Engine already exists (`generate_rubric_from_task` in `rubric.py:317-387`).
- Add wizard step between Step 2 (eval data) and Step 3 (budget): "Review rubric".
- Shows generated criteria with weight sliders + edit/delete UI.

### 7. Call-graph severity on lineage

- Add `severity: Literal["low","medium","high"] | None = None` to `LineageNode`.
- Populate from `Diagnosis.failure_modes[].severity` (already typed in `api/models.py:40-43`).
- Storage migration: `ALTER TABLE lineage_nodes ADD severity TEXT NULL`.
- Frontend: `LineageTree` node coloring; `NodeDetailPanel` severity badge.

---

## Open decisions

- **Naming.** "Bake-off" / "matrix" / "showdown" / "compare" — defer; current spec uses "bake-off" as working term.
- **Project codename.** Earlier teammate drafts used "Anvil"; user has flagged the name as not final. Defer.

## Risks

- **OpenRouter rate limits.** A 30-seat council × 30 tasks × 5 models = 4,500 calls per bake-off. Mitigation: concurrency cap, retry-with-jitter, per-model fallback roster (drop a model from the roster if it 429s persistently).
- **LLM-generated ideal outputs are weak signal.** Mitigation: UI clearly marks `source="llm"` cells with a visible badge; recommend in copy that the user provide ideal outputs for ≥ 5 critical tasks.
- **Cost runaway.** Mitigation: pre-flight estimate endpoint + hard caps configurable in wizard step 4 + halt endpoint.
- **Council variance is still LLM-on-LLM.** Known limit (matches teammate's v3.2 reckoning that "LLM-reviewing-LLM shares blind spots"). 30-judge averaging across 10 model families mitigates but does not eliminate. Honest framing in pitch: council reduces single-judge variance, not LLM-judge bias.
- **Repo cloning is slow / fragile.** Mitigation: 30-second clone timeout, 100 MB size cap, explicit error messages, ephemeral cleanup.
- **Persona prompts are hand-crafted; quality varies.** Mitigation: a small set of well-tested personas (~15) is safer than 30 generic ones for v1.

## Acceptance criteria (Phase 1 overall)

- [ ] `Evaluator` protocol unified; existing loop tests pass without modification.
- [ ] Wizard exposes per-role model picker (executor / judge / mutator) backed by OpenRouter catalog.
- [ ] Council evaluator runs 30 seats in ≤ 15 seconds parallel wall-time and ≤ $0.05 per trace.
- [ ] Bake-off: repo URL → 30 proposed tasks → 5 × 30 matrix complete in ≤ 5 minutes wall.
- [ ] Matrix view: sortable by score / cost / score-per-$; cell drill-in works.
- [ ] 6-dim preset selectable in wizard.
- [ ] No regression in existing loop behavior.
- [ ] Cost pre-flight blocks runs over hard cap.

## Out of scope (deferred)

| Item | Deferred to |
|------|-------------|
| Hypothesis property tests | Phase 2 |
| Step 2.5 rubric review UI | Phase 2 |
| Lineage severity field + UI | Phase 2 |
| Bake-off task category clustering | v1.1 |
| File upload / private repos | v1.1 |
| Council Stage 2 (peer review) | v1.1 |
| Council Stage 3 (chairman synthesis) | v1.1 |
| Bake-off + per-cell evolution | v2 |
| Custom rubric editor in wizard | v2 |

---

## Appendix A — Module/file checklist

**New files**

- `src/escalon/eval/base.py`
- `src/escalon/eval/council.py`
- `src/escalon/eval/personas.yaml`
- `src/escalon/eval/openrouter_client.py`
- `src/escalon/bakeoff/__init__.py`
- `src/escalon/bakeoff/config.py`
- `src/escalon/bakeoff/explorer.py`
- `src/escalon/bakeoff/proposer.py`
- `src/escalon/bakeoff/runner.py`
- `src/escalon/bakeoff/storage.py`
- `src/escalon/bakeoff/api.py`
- `escalon-web/src/lib/openrouter.ts`
- `escalon-web/src/components/CouncilHistogram.tsx`
- `escalon-web/src/components/BakeoffWizard.tsx`
- `escalon-web/src/components/BakeoffMatrix.tsx`
- `escalon-web/src/components/BakeoffCellDetail.tsx`
- `escalon-web/src/routes/BakeoffNew.tsx`
- `escalon-web/src/routes/BakeoffViewer.tsx`

**Modified files**

- `src/escalon/eval/rubric.py` (`RubricEvaluator` shim, `RUBRIC_PRESET_6DIM` constant)
- `src/escalon/loop/real_pipeline.py` (Evaluator instance instead of `eval_fn` closure; read pipeline models from config)
- `src/escalon/loop/engine.py` (call `evaluator.score()`; merge `eval_metadata` into lineage)
- `src/escalon/loop/lineage.py` (`eval_metadata` field on `LineageNode`)
- `src/escalon/loop/config.py` (`evaluator` field, `models: PipelineModels` block)
- `src/escalon/api/models.py` (`PipelineModels` model)
- `src/escalon/api/routes.py` (mount bake-off router; `GET /api/openrouter/models`)
- `src/escalon/api/main.py` (register bake-off router)
- `src/escalon/loop/storage.py` (add `eval_metadata` column to lineage)
- `escalon-web/src/App.tsx` (register bake-off routes)
- `escalon-web/src/components/wizard/Step1Agent.tsx` (rubric preset picker, model picker)
- `escalon-web/src/components/NodeDetailPanel.tsx` (council histogram)
- `pyproject.toml` (deps: `pyyaml` if not already present)

## Appendix B — Sequencing within Phase 1

Recommended implementation order:

1. **Phase 0** — Evaluator protocol + RubricEvaluator wrap. Half day. Unblocks everything.
2. **Pipeline model config** — Wizard plumbing. Half day. Unblocks council + bake-off model pickers.
3. **OpenRouter client** — Async wrapper with retry/jitter. Half day. Used by council and bake-off runner.
4. **Council evaluator (Stage 1)** — Module + persona library + result aggregation. 1 day.
5. **Council histogram UI** — `NodeDetailPanel` integration. Half day.
6. **6-dim preset** — Trivial. Quarter day.
7. **Bake-off backend** — explorer, proposer, runner, storage, API. 2 days.
8. **Bake-off frontend** — wizard, matrix view, cell detail. 1.5 days.
9. **End-to-end smoke + cost-cap testing** — Half day.

Total Phase 1 estimate: ~6-7 days for a focused team. Tight for hackathon timeline; council + bake-off are load-bearing; 6-dim preset and pipeline model config are fast wins.
