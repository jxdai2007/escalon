# escalon Autoresearch Loop — Design Spec

**Layer:** 2 of 7 (escalon platform build stack)
**Status:** APPROVED (post-brainstorm, 2026-04-24)
**Supersedes:** one-shot execution orchestrator in `docs/DESIGN.md` §5.8
**Related specs:** TBD — Layer 1 (eval stack, 80% designed in `docs/DESIGN.md`), Layer 3 (version tree), Layer 4 (agent builder), Layer 5 (intake wizard), Layer 6 (dashboard UI), Layer 7 (platform)

---

## 0. Context

escalon pivoted from one-shot optimizer to **autoresearch platform for AI agents**. The vision: a CORAL/Karpathy-autoresearch style loop applied at the agent level — iteratively modify, eval, accept-or-revert, until the agent is better at its task. Any input shape (task description, code, or examples) flows through an intake wizard into the loop.

This spec defines Layer 2: the autoresearch loop itself. The loop is the organizing principle — everything else (builder, intake, dashboard) plugs into its interface.

**Core design decisions (locked in brainstorm):**

1. Input is open-ended, confirmed via intake chat (Layer 5) before this layer runs.
2. Loop mode = **hybrid**: `one_shot` (finite budget) or `continuous` (runs until paused).
3. Eval inputs come from tiered dataset match with human confirmation; else user uploads seed `(task, inputs, ideal_outputs)` (Layer 1 concern).
4. Agent builder = **option D**: template-first, codegen mutation strategies available inside the loop (Layer 4 concern; this spec defines the plugin interface).
5. Tree viz is **strict top-down**: each layer = one accepted improvement. Failed iters = dead-end siblings at same layer. User can click any node, inspect strategy + failure reason, and propose retries or custom strategies.

---

## 1. Purpose + Interface

### Purpose

Orchestrate iterative improvement of an agent via:

```
diagnose → meta-select strategy → build variant → eval → accept-or-revert → repeat
```

Until budget exhausted or user halts. Produces a lineage tree, a current-best agent, and an event stream for live dashboard.

### Inputs

```python
class LoopConfig(BaseModel):
    agent: AgentVersion                      # v0 baseline, runnable
    eval_batch: list[Example]                # {input, ideal_output?} pairs, N=20 default
    rubric: Rubric                           # from Layer 1 (AdaRubric or hand-written)
    strategy_library: list[Strategy]         # v0 5 + codegen mutators (§3)
    diagnose_fn: Callable                    # (agent, traces) → Diagnosis (from Layer 1)
    mode: Literal["one_shot", "continuous"]
    budget: Budget                           # §4
    accept_threshold: float = 0.01           # minimum delta to count as improvement
    user_queue: asyncio.Queue[UserDirective] # user suggestions; loop checks every iter
```

### Outputs (live, via event stream)

```
event: baseline_scored         data: { score, per_criterion, noise_sigma }
event: iteration_start         data: { iter, parent_version_id }
event: diagnosis_done          data: { failure_modes, blame, root_cause }
event: strategy_picked         data: { strategy, target, rationale, expected_gain, source: "auto"|"user" }
event: variant_built           data: { version_id, diff }
event: variant_build_failed    data: { strategy, error }
event: variant_scored          data: { version_id, score, delta, per_criterion }
event: variant_accepted        data: { new_best_id, new_layer }
event: variant_rejected        data: { version_id, reason, failing_examples: [...] }
event: layer_advanced          data: { new_layer, new_best_id, spine_path }
event: user_directive          data: { kind, details }
event: failure_logged          data: { node_id, reason, criteria_scores }
event: evaluator_degraded      data: { tie_rate }
event: regression_detected     data: { node_id, rollback_reason }
event: loop_paused             data: { reason }
```

### Terminal state

```python
class LoopResult(BaseModel):
    loop_id: str
    current_best: AgentVersion
    lineage: LineageTree
    iterations: int
    total_cost_usd: float
    halt_reason: Literal["budget_iter", "budget_cost", "budget_wall",
                         "plateau", "user", "evaluator_unreliable",
                         "agent_broken", "cost_volatile"]
```

### Design choice: event-sourced

The loop is event-sourced. Every iter emits events to an append-only log (SQLite `events` table). Dashboard subscribes via SSE, supports replay on reconnect. Simplifies debugging, enables continuous-mode UX ("user checks in 3 hours later" = replay events since last-seen `sequence_id`), and makes crash recovery trivial (re-derive lineage from log).

---

## 2. Core Iteration Algorithm

```python
async def run_loop(cfg: LoopConfig, emit: EventEmitter) -> LoopResult:
    loop_id = uuid4().hex
    state = LoopState(loop_id=loop_id, started_at=datetime.utcnow())

    # BASELINE
    baseline_scores = []
    for _ in range(3):                                    # noise floor (§6.1)
        traces_0, score_0 = await evaluate(cfg.agent, cfg.eval_batch, cfg.rubric)
        baseline_scores.append(score_0)
    baseline_mean = mean(baseline_scores)
    baseline_sigma = stdev(baseline_scores)
    lineage = LineageTree(root=cfg.agent, root_score=baseline_mean)
    current_best = cfg.agent
    current_best.score = baseline_mean
    emit("baseline_scored", {
        "score": baseline_mean,
        "noise_sigma": baseline_sigma,
        "per_criterion": score_breakdown(traces_0, cfg.rubric),
    })

    # LOOP
    plateau_counter = 0
    while not state.halt_requested:
        exhausted, reason = cfg.budget.exhausted(state)
        if exhausted:
            return finalize(lineage, current_best, reason, state)

        state.iter_n += 1
        parent = current_best                             # strict top-down: parent is always best
        emit("iteration_start", {"iter": state.iter_n, "parent_version_id": parent.id})

        # 1. DIAGNOSE parent using its own latest traces
        diagnosis = await cfg.diagnose_fn(parent, lineage.traces_of(parent))
        emit("diagnosis_done", diagnosis.dict())

        # 2. USER DIRECTIVE vs META-SELECT
        if not cfg.user_queue.empty():
            directive = await cfg.user_queue.get()
            pick = await resolve_directive(directive, cfg, diagnosis)
            pick.source = "user"
            emit("user_directive", {"kind": directive.kind, "details": directive.dict()})
        else:
            prior_failures = failure_corpus.search(parent.arch_profile, diagnosis.summary())
            pick = await meta_select(
                arch=parent.arch_profile,
                diagnosis=diagnosis,
                rubric=cfg.rubric,
                library=cfg.strategy_library,
                local_history=lineage.failures_for(parent),
                prior_failures=prior_failures,
            )
            if pick is None:
                plateau_counter += 1
                if cfg.budget.plateau_patience and plateau_counter >= cfg.budget.plateau_patience:
                    return finalize(lineage, current_best, "plateau", state)
                continue
            pick.source = "auto"
        emit("strategy_picked", pick.dict())

        # 3. BUILD variant (may retry within codegen bounds, §6.3)
        strategy_impl = REGISTRY[pick.strategy]                # resolve name → Strategy instance
        try:
            variant = await strategy_impl.apply(
                agent=parent,
                target=pick.target,
                failure_examples=lineage.worst_traces_of(parent, k=5),
                rubric=cfg.rubric,
            )
        except BuildError as e:
            emit("variant_build_failed", {"strategy": pick.strategy, "error": str(e)})
            plateau_counter += 1
            continue

        # Duplicate guard (§6.6)
        if lineage.has_canonical(variant):
            emit("variant_rejected", {
                "version_id": variant.id, "reason": "duplicate", "failing_examples": [],
            })
            continue
        emit("variant_built", {"version_id": variant.id, "diff": variant.diff(parent)})

        # 4. EVAL variant
        traces_v, score_v = await evaluate(variant, cfg.eval_batch, cfg.rubric)
        delta = score_v - current_best.score
        emit("variant_scored", {
            "version_id": variant.id,
            "score": score_v,
            "delta": delta,
            "per_criterion": score_breakdown(traces_v, cfg.rubric),
        })

        # 5. ACCEPT or REVERT
        node = lineage.add(
            variant=variant, parent=parent, score=score_v,
            traces=traces_v, pick=pick, delta=delta,
        )
        if delta > cfg.accept_threshold:
            # Spot-check against regression (§6.5)
            ok, spot_msg = await spot_check(variant, cfg.eval_batch, score_v, baseline_sigma)
            if not ok:
                node.accepted = False
                node.failure_reason = f"regression_detected: {spot_msg}"
                emit("regression_detected", {"node_id": node.id, "rollback_reason": spot_msg})
                plateau_counter += 1
                continue
            current_best = variant
            current_best.score = score_v
            parent_node = lineage.nodes[parent.id]             # current_best is AgentVersion; look up its node
            node.accepted = True
            node.layer = parent_node.layer + 1
            plateau_counter = 0
            lineage.advance_spine(node.id)
            emit("variant_accepted", {"new_best_id": variant.id, "new_layer": node.layer})
            emit("layer_advanced", {
                "new_layer": node.layer,
                "new_best_id": variant.id,
                "spine_path": lineage.accepted_spine,
            })
        else:
            node.accepted = False
            node.failure_reason = build_failure_reason(score_v, current_best.score, traces_v, cfg.rubric)
            failure_corpus.record(
                arch=parent.arch_profile,
                diagnosis_summary=diagnosis.summary(),
                strategy=pick.strategy.name, target=pick.target,
                delta=delta, reason=node.failure_reason,
            )
            emit("variant_rejected", {
                "version_id": variant.id,
                "reason": node.failure_reason,
                "failing_examples": worst_examples(traces_v, cfg.rubric, k=3),
            })
            emit("failure_logged", {
                "node_id": node.id, "reason": node.failure_reason,
                "criteria_scores": score_breakdown(traces_v, cfg.rubric),
            })
            plateau_counter += 1
            if cfg.budget.plateau_patience and plateau_counter >= cfg.budget.plateau_patience:
                return finalize(lineage, current_best, "plateau", state)

    return finalize(lineage, current_best, "user", state)
```

### Key properties

- **One strategy per iter.** Cleaner lineage, sequential reasoning. Optional `parallel_k` flag (v1) allows k parallel variants competing per iter; dashboard still renders linearly.
- **Diagnosis runs every iter.** Agent changed → failure modes changed. Cached per variant id.
- **History-aware meta-select.** Local failures (this loop) + prior failures (cross-loop corpus via HNSW-nearest-neighbor on `(arch, diagnosis)` embedding) prevent repeated losing picks.
- **Strict top-down tree.** `parent = current_best` always. No branch exploration in v0. Failed variants = dead-end children at same layer.

### Lineage data model

```python
class LineageNode(BaseModel):
    id: str                                  # hash(parent_id, strategy, target, ts)
    parent_id: Optional[str]
    version: AgentVersion
    score: float
    delta_from_parent: float
    strategy: str
    target: str
    rationale: str
    source: Literal["auto", "user"]          # user-directed or auto-picked
    failure_reason: Optional[str]            # None if accepted
    accepted: bool
    layer: int                               # 0 = baseline, +1 per accept
    diff_from_parent: dict                   # prompt changes, block adds, etc.
    per_criterion_scores: dict
    trace_sample_ids: list[str]              # for drill-down viewer
    ts: datetime

class LineageTree(BaseModel):
    loop_id: str
    root_id: str
    current_best_id: str
    nodes: dict[str, LineageNode]
    accepted_spine: list[str]                # chain of accepted ids from root; len == current_layer + 1

    def add(...) -> LineageNode: ...
    def advance_spine(node_id: str): ...
    def failures_for(agent) -> list[LineageNode]: ...
    def worst_traces_of(agent, k: int) -> list[Trace]: ...
    def has_canonical(variant) -> bool: ...  # duplicate detection
    def traces_of(agent) -> list[Trace]: ...
```

### Failure corpus (cross-loop learning)

```python
class FailureCorpus:
    """Append-only, cross-loop. Makes escalon smarter over time."""

    def record(
        self,
        arch: ArchProfile,
        diagnosis_summary: str,
        strategy: str,
        target: str,
        delta: float,
        reason: str,
    ) -> None:
        """Embeds (arch, diagnosis_summary), stores alongside (strategy, target, delta, reason)."""

    def search(self, arch: ArchProfile, diagnosis_summary: str, k: int = 10) -> list[PriorFailure]:
        """HNSW-nearest-neighbor over (arch, diagnosis) embeddings.
        Returns strategies that failed on similar agents. Meta-selector uses this to deprioritize losers."""
```

Backed by AgentDB with ONNX embeddings (384-dim). Storage cheap — one row per rejection.

---

## 3. Strategy Plugin Interface

Every strategy implements a uniform protocol. This is the extension point for Layer 4 (agent builder) and user-provided custom strategies.

```python
class Strategy(Protocol):
    name: str                                # "prompt-rewrite", "critic-insert", etc.
    kind: Literal["mutate", "codegen"]       # codegen = needs sandbox
    expected_cost_usd: float                 # rough per-apply estimate
    applicability: set[str]                  # task-property tags it fits
    forbidden_on: set[str]                   # task-property tags it fails on (per rules.py)

    async def applicable(
        self,
        agent: AgentVersion,
        diagnosis: Diagnosis,
        task_properties: set[str],
    ) -> tuple[bool, str]:
        """Hard rules + soft fit check. Meta-selector pre-filters with this."""

    async def apply(
        self,
        agent: AgentVersion,
        target: str,
        failure_examples: list[Trace],
        rubric: Rubric,
    ) -> AgentVersion:
        """Return new agent version. Raise BuildError on invalid mutation."""

    def explain(self, pick: StrategyPick) -> str:
        """Human-readable 1-line explanation for dashboard."""
```

### Failure contract

```python
class BuildError(Exception):
    reason: Literal["invalid_target", "sandbox_timeout", "codegen_unparseable",
                    "rule_vetoed", "execution_failed"]
    detail: str
```

Loop catches `BuildError` → emits `variant_build_failed` → counts toward plateau → continues.

### Registry

```python
# src/escalon/strategies/registry.py
REGISTRY: dict[str, Strategy] = {}

def register(cls: type[Strategy]):
    REGISTRY[cls.name] = cls()
    return cls

@register
class PromptRewrite(Strategy):
    name = "prompt-rewrite"
    kind = "mutate"
    expected_cost_usd = 0.01
    applicability = {"any"}
    forbidden_on = set()
    ...
```

Library = view over registry. Meta-selector sees all registered strategies. Runtime registration:

```python
def register_custom(name: str, code: str) -> Strategy:
    """User-provided Python mutator. Compiled in sandbox, added to registry for this loop only."""
```

### Codegen strategy exemplar (Layer 4 preview)

```python
@register
class CustomBlockSynth(Strategy):
    name = "custom-block-synth"
    kind = "codegen"
    expected_cost_usd = 0.10                  # Opus synth + sandbox + retries

    async def apply(self, agent, target, failure_examples, rubric):
        spec = await opus_synthesize_block_spec(
            parent_agent=agent, target=target,
            failures=failure_examples, rubric=rubric,
        )
        block_code = await opus_generate_code(spec)
        sandbox_result = await sandbox.run_block_smoketest(block_code, examples=failure_examples[:3])
        if not sandbox_result.ok:
            raise BuildError("codegen_unparseable", sandbox_result.error)
        return agent.insert_block(spec, code=block_code)
```

Codegen = same interface as mutate strategies. The loop does not special-case them — only the `MAX_CODEGEN_PER_LOOP` cap (§6.3) treats them differently.

### v0 strategy library (inherited from `docs/DESIGN.md` §5.7)

1. `prompt-rewrite` — always safe
2. `critic-insert` — always safe
3. `self-consistency` — forbidden on `no_verifiable_signal`
4. `self-refine` — forbidden on `math_reasoning`, `pure_verification`
5. `context-compress` — forbidden on `multi_hop_reasoning`

### v0 codegen strategies (new, this layer)

6. `custom-block-synth` — Opus invents a new block for the diagnosed failure mode
7. `refactor-pipeline` (stretch) — Opus rewrites topology (sequential → parallel + merger)

### Hard rules module

`src/escalon/introspect/rules.py` retains `FORBIDDEN` table from `docs/DESIGN.md` Appendix F. Meta-selector vetoes picks whose `(strategy, task_property)` tuple matches `FORBIDDEN` before calling `applicable()`.

---

## 4. Budget + Stopping Criteria

```python
class Budget(BaseModel):
    max_iterations: Optional[int] = None
    max_cost_usd: Optional[float] = None
    max_wall_seconds: Optional[int] = None
    plateau_patience: Optional[int] = 3       # consecutive non-accepts → halt. None = off

    def exhausted(self, state: LoopState) -> tuple[bool, str]:
        if self.max_iterations and state.iter_n >= self.max_iterations:
            return True, "budget_iter"
        if self.max_cost_usd and state.total_cost >= self.max_cost_usd:
            return True, "budget_cost"
        if self.max_wall_seconds and state.elapsed() >= self.max_wall_seconds:
            return True, "budget_wall"
        if self.plateau_patience and state.plateau_counter >= self.plateau_patience:
            return True, "plateau"
        return False, ""
```

### Presets

| Preset | iters | cost | wall | plateau | Use case |
|---|---|---|---|---|---|
| `quick` | 5 | $1 | 5 min | 2 | demo / first taste |
| `standard` | 20 | $5 | 30 min | 3 | default one-shot |
| `deep` | 100 | $25 | 4 hr | 5 | serious one-shot |
| `continuous` | None | None | None | None | always-on mode |

### Cost tracking

All LLM calls route through `cost_meter.record(provider, tokens_in, tokens_out)`. Loop checks `state.total_cost` between iters (not mid-iter — cleaner). Exception: hard per-iter cap of `2 × expected_cost` to abort runaway iterations (§6.8).

### Cost pre-flight estimator

```python
def estimate(cfg: LoopConfig, budget: Budget) -> CostEstimate:
    per_iter = (
        diagnose_cost(cfg.agent)
        + meta_select_cost()
        + mean_strategy_cost(cfg.strategy_library)
        + eval_batch_cost(cfg.eval_batch, cfg.rubric)
    )
    return CostEstimate(
        per_iter_mean=per_iter,
        expected_total=per_iter * (budget.max_iterations or 20),
        max_cap=budget.max_cost_usd,
    )
```

Dashboard renders: `"Estimated cost: $4–7. Your cap: $5. ~15–18 iterations expected."`

### Halt reasons (user-visible)

| Reason | Meaning | Dashboard action |
|---|---|---|
| `plateau` | library + budget exhausted of useful picks | "Expand library / add examples to unlock more." |
| `budget_iter` / `budget_cost` / `budget_wall` | hit cap | Offer "continue with +N iters / +$M" button |
| `user` | user clicked halt | Offer resume |
| `evaluator_unreliable` | judge panel returned mostly ties | Re-seed rubric, more examples |
| `agent_broken` | >30% of eval examples errored | Point at traces |
| `cost_volatile` | >3 per-iter cost overruns in 10 iters | Inspect rubric / AdaRubric cache |

### Kill switch

- Env var `ESCALON_KILL_ALL=1` + SIGTERM → saves state, emits `loop_paused(reason="kill_switch")`, exits cleanly. Safety against runaway continuous loops.

---

## 5. Mode Specifics

### 5.1 One-shot mode (default)

- Synchronous-ish. User clicks "optimize" → loop runs to budget exhaustion → returns.
- Backend: single asyncio task. Dashboard holds SSE connection open.
- Typical wall time: 5–30 min (`quick` / `standard`).
- User closes browser mid-run → loop continues, result stored, user reopens → sees completed result.

### 5.2 Continuous mode

- No budget caps, no plateau halt. Runs until user pauses.
- Backend: detached background asyncio task. State persisted per iter.
- User experience:
  - Start → loop begins, UI shows "running since 14:32, iter 47, current best v38 (+0.18)."
  - Close tab, return hours later → dashboard reconnects, event replay from last-seen `sequence_id` rebuilds full tree.
  - Click pause → loop finishes current iter cleanly, saves state, emits `loop_paused(reason="user")`.
  - Click resume → loop picks up from saved state.

### 5.3 Implementation choice for continuous backend

| Option | Summary | Cost |
|---|---|---|
| **A.** `asyncio.create_task` detached | Single-process background task, SQLite for state | 1–2 hr. Survives tab close, not server restart (unless state replay). |
| **B.** Process pool (multiprocessing) | Separate process per loop, survives server crashes | 3–4 hr. IPC overhead. |
| **C.** Job queue (Celery/RQ + Redis) | Industrial. Scales to N concurrent loops | 6–8 hr. Right answer for platform (Layer 7). |

**v0 choice: A.** Upgrade to C at Layer 7. Event-log replay makes A tolerable — server restart loses ~1 iter, not the run.

### 5.4 Mode switching mid-run

- User starts `one_shot`, wants more: click "upgrade to continuous" → budget caps removed inline, loop keeps running.
- After halt: click "continue with +N iters" → **new loop instance** starts from prior best as new baseline. Linked via `continues_from_loop_id`. Keeps trees clean.

### 5.5 Event replay contract

```python
class Event(BaseModel):
    loop_id: str
    sequence_id: int                          # monotonic per loop
    ts: datetime
    kind: str
    data: dict
```

Stored in `events` table. Frontend sends last-seen `sequence_id` on reconnect → gets delta. Sequence ids let us cheaply support "scrub through history" on dashboard.

### 5.6 Demo strategy

- **Live `quick` one-shot** for demo stage → tree grows layer by layer on screen in 5 minutes.
- **Continuous toggle** shown in UI — tell judges "imagine leaving this running overnight" without actually demoing a long run.
- **Pre-recorded `deep` run** result as side-by-side: "here's 4 hours of autoresearch" → impressive static lineage tree image.

---

## 6. Failure Handling + Edge Cases

### 6.1 Eval noise floor

Rubric scores have variance. `delta = +0.002` is noise.

- `accept_threshold = 0.01` default.
- **Noise floor measurement:** re-eval baseline 3× at loop start → `baseline_sigma = stdev`. Dashboard shows `"+0.03 (3σ above noise)"` per accepted hop. One-time cost ~$0.40.

### 6.2 Strategy build failures

`BuildError` on `apply()`:

```python
except BuildError as e:
    emit("variant_build_failed", {"strategy": pick.strategy.name, "error": str(e)})
    failed_strategies_this_iter.add(pick.strategy.name)
    plateau_counter += 1
```

If 3+ strategies fail same iter → plateau counts harder.

### 6.3 Codegen runaway

```python
MAX_CODEGEN_RETRIES = 2                       # inside one apply()
MAX_CODEGEN_PER_LOOP = 5                      # hard cap across loop
```

After loop-wide cap: codegen strategies auto-removed from library for remaining iters. Mutation-only continues.

### 6.4 Evaluator degradation (tie storm)

Judge panel returns `tie` on every pair (all 3 swap-flip on position):

- Detect: `tie_rate > 0.5` in tournament → emit `evaluator_degraded`.
- Current iter treated as `pick is None` (plateau count).
- 3 consecutive evaluator_degraded events → halt with `evaluator_unreliable`.

### 6.5 Regression spot-check

After acceptance, re-eval variant on 5 random examples from eval batch. If score drops > 2σ from claimed score: revert acceptance, flag orange on dashboard, emit `regression_detected`. Cost: ~$0.20 per accept. Hard protection against noisy-eval false positives cascading.

### 6.6 Circular mutation (duplicate detection)

```python
def canonical_form(variant: AgentVersion) -> str:
    """Hash of normalized (prompt text, block graph, model assignments). Stable under whitespace/order."""

if lineage.has_canonical(variant):
    emit("variant_rejected", {"reason": "duplicate"})
    # Not a real fail — don't count toward plateau. Pass hash to meta-selector next iter to bias away.
```

### 6.7 User directive conflicts

- FIFO queue, one directive popped per iter.
- Dashboard shows queue length ("2 pending suggestions").
- User can cancel pending directives (remove by id from queue).

### 6.8 Cost overrun (per-iter)

Hard cap: `2 × expected_cost`. If crossed: abort current iter, log `iter_cost_overrun`, skip accept decision, plateau_counter += 1. If 3 overruns in 10 iters → halt with `cost_volatile`.

### 6.9 Agent runtime errors

User's agent raises on eval examples:

- Recorded as `eval_error`, score = 0 for that example.
- If >30% of batch errors → halt with `agent_broken`. Dashboard shows traces.

### 6.10 Crash consistency

Staged commits per iter:
1. `applied` — variant built, before evaluate()
2. `persisted` — agent code/spec saved
3. `evaluated` — scores in
4. `accepted` — spine advanced (or rejected)

Crash recovery: on restart, inspect loop state. Any `applied` without `evaluated` → roll back, re-run that iter from `meta_select`. No corrupted lineage.

---

## 7. Storage Schema

```sql
CREATE TABLE loops (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    budget_json TEXT NOT NULL,
    continues_from_loop_id TEXT REFERENCES loops(id),
    started_at TEXT DEFAULT CURRENT_TIMESTAMP,
    halt_reason TEXT,
    halted_at TEXT
);

CREATE TABLE lineage_nodes (
    id TEXT PRIMARY KEY,
    loop_id TEXT NOT NULL REFERENCES loops(id),
    parent_id TEXT REFERENCES lineage_nodes(id),
    version_json TEXT NOT NULL,             -- AgentVersion serialized
    score REAL NOT NULL,
    delta_from_parent REAL NOT NULL,
    strategy TEXT,
    target TEXT,
    rationale TEXT,
    source TEXT,                             -- "auto" | "user"
    failure_reason TEXT,                     -- NULL if accepted
    accepted INTEGER NOT NULL,
    layer INTEGER NOT NULL,
    diff_json TEXT NOT NULL,
    per_criterion_json TEXT NOT NULL,
    ts TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE events (
    loop_id TEXT NOT NULL REFERENCES loops(id),
    sequence_id INTEGER NOT NULL,
    ts TEXT DEFAULT CURRENT_TIMESTAMP,
    kind TEXT NOT NULL,
    data_json TEXT NOT NULL,
    PRIMARY KEY (loop_id, sequence_id)
);

CREATE TABLE failure_corpus (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    arch_profile_json TEXT NOT NULL,
    arch_diagnosis_embedding BLOB NOT NULL,  -- 384-dim ONNX
    diagnosis_summary TEXT NOT NULL,
    strategy TEXT NOT NULL,
    target TEXT,
    delta REAL NOT NULL,
    reason TEXT NOT NULL,
    ts TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE traces (
    id TEXT PRIMARY KEY,
    lineage_node_id TEXT NOT NULL REFERENCES lineage_nodes(id),
    example_idx INTEGER NOT NULL,
    input_json TEXT NOT NULL,
    output TEXT,
    trace_json TEXT NOT NULL,
    error TEXT,                              -- set if eval_error
    rubric_score REAL
);
```

Indexes: `(loop_id, sequence_id)` on `events` for replay; `(loop_id, layer)` on `lineage_nodes` for tree rendering; HNSW on `failure_corpus.arch_diagnosis_embedding` (via AgentDB).

---

## 8. Dashboard Viz Contract (preview for Layer 6)

Layer 6 consumes this loop's output. This section locks the data contract so Layer 6 can be designed independently.

### Tree rendering

- **Top-down.** Root (baseline) at top. Each accepted variant below, one per layer.
- **Layers = accepted hops.** Failed iters = siblings at their parent's layer (horizontal fan).
- **Spine = colored accepted path.** Edge color encodes `delta_from_parent` magnitude (dim green → bright green). User directives = purple. Codegen mutations = orange.

### Node click → side panel

- Strategy + target + rationale
- Diff vs parent (prompt changes, block adds/removes — rendered as code diff or graph diff)
- Score breakdown per criterion
- If failed: `failure_reason` + top-3 failing example traces
- "Retry with tweak" button → opens directive form → pushes to `user_queue`

### Controls

- Pause / resume / halt.
- "Propose strategy" form: strategy dropdown + target picker, or free-text NL instruction.
- "Custom code" textbox: pastable Python → sandbox → `register_custom()`.
- Mode toggle: one-shot ↔ continuous (live switchable).

### Live updates

- SSE stream from `/api/loops/{loop_id}/events?since={sequence_id}`.
- Dashboard appends events to local state, redraws tree.
- Reconnect-safe: on open, pass last-seen `sequence_id`; server replays delta.

---

## 9. API Contract (new endpoints)

```
POST   /api/loops                              { agent_id, config } → { loop_id }
POST   /api/loops/{loop_id}/start              { mode, budget } → ()
GET    /api/loops/{loop_id}/events?since=N     SSE stream
POST   /api/loops/{loop_id}/pause              () → ()
POST   /api/loops/{loop_id}/resume             () → ()
POST   /api/loops/{loop_id}/halt               () → ()
POST   /api/loops/{loop_id}/directives         UserDirective → { accepted, queue_position }
DELETE /api/loops/{loop_id}/directives/{id}    () → ()
GET    /api/loops/{loop_id}/tree               → LineageTree
GET    /api/loops/{loop_id}/nodes/{node_id}    → LineageNode (full detail)
GET    /api/loops/{loop_id}/result             → LoopResult (after halt)
POST   /api/loops/{loop_id}/continue           { extra_budget } → { new_loop_id }  # fresh loop from prior best
```

Old `/api/agents/{id}/optimize` (from `docs/DESIGN.md` §6) is superseded by this endpoint set.

---

## 10. Risks + Mitigations

| Risk | P | Impact | Mitigation |
|---|---|---|---|
| Eval noise floods accept threshold | Med | Drift / false wins | Noise-floor σ measurement (§6.1) + regression spot-check (§6.5) |
| Plateau halts too eagerly | Med | Short runs | `plateau_patience` configurable + user can override with directives |
| Continuous mode loop leaks memory over days | Med | OOM | Per-iter state persist + restart-safe replay (§6.10) |
| Codegen infinite retry | High | Cost burn | `MAX_CODEGEN_RETRIES` + `MAX_CODEGEN_PER_LOOP` (§6.3) |
| User floods directive queue | Low | Loop ignores auto-picks | FIFO + visible queue depth + cancel button |
| Failure corpus grows unbounded | Low | Storage / search slowdown | Cap at 100k rows, FIFO eviction. Ample for hackathon scale. |
| AgentDB HNSW dependency for failure search breaks | Low | No cross-loop learning | Fall back to in-memory list + cosine sim for first 1k entries |
| SSE connection drops on dashboard | Low | UX jank | Replay by `sequence_id` on reconnect (§5.5) |
| Duplicate detection misses semantic dups (prompt rewritten to different words, same meaning) | Med | Wasted iters | Accept cost; downstream layer can add embedding-based dup check |

---

## 11. Hackathon Slice (v0 scope for this layer)

Per Q5 in brainstorm, user chose "build everything" → this spec covers full design. For hackathon deliverable:

**Must ship for layer 2:**
- Core loop algorithm (§2) with strict top-down tree
- Budget + plateau halting (§4)
- One-shot mode (§5.1)
- Strategy plugin interface (§3) + 5 v0 strategies (prompt-rewrite, critic-insert, self-consistency, self-refine, context-compress)
- Event stream + lineage storage (§7)
- Regression spot-check (§6.5)
- Noise-floor measurement (§6.1)

**Stretch (if hour-44 checkpoint ahead):**
- Continuous mode (§5.2) — asyncio detach only, no job queue
- Failure corpus cross-loop learning (§2)
- User directives / retry (§2, §6.7)
- Codegen strategies (`custom-block-synth`)

**Cut for v1:**
- `parallel_k` variant competition
- `refactor-pipeline` codegen strategy
- Mode-switch-mid-run (`/continue` endpoint)
- Regression spot-check tuning on noise model

---

## 12. Open Questions

1. **Accept threshold calibration** — is `0.01` the right default, or should it be `k × baseline_sigma` (e.g., `2σ`)? Data-driven default emerges from first 3 runs. Default to `max(0.01, 2 × baseline_sigma)`.
2. **Variant canonical form hashing** — semantic dup detection requires embedding. v0 does structural hash only. Accept semantic-dup waste.
3. **User NL directive → strategy mapping** — Opus transpile reliability? Needs dogfooding. Fallback: show user Opus's transpilation, require confirm before queueing.
4. **Failure corpus privacy/sharing** — is it per-user or global across platform? Global = more signal, privacy concern. v0 = local only. Layer 7 decides.
5. **Cost per iter for codegen strategies** — `expected_cost_usd = 0.10` is rough. Meter and adjust from real runs.
