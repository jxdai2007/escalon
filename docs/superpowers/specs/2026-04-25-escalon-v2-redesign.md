# escalon v2 — Agent-Agnostic Pipeline with Co-Evolving Evaluator and Research-Loop Discovery

**Status:** brainstormed and approved 2026-04-25; spec for implementation planning.
**Supersedes:** the custom-agent / custom-eval portions of `docs/DESIGN.md` §6 and §7. The 3-stage AdaRubric pipeline (§5.2), the SBC-grounded diagnoser (§5.5), the meta-selector core (§5.6), and the strategy library (§5.7) are kept and extended, not replaced.
**Origin:** brainstorming session 2026-04-25; the live product had hardcoded the 3 reference agents (humor / coder / rag) into the runtime, the wizard's "describe an agent" / "manual eval rows" / "parallel branches" / "rubric override" / "model picker" inputs were schema-only theatre, and the bake-off front door required a codebase URL. This redesign closes those gaps and adds three deliberate research-flashy moves (per-criterion council scoring, evaluator co-evolution, discovery loop) that align with papers we already cite.

---

## 1. Mission

Restated: **drop in any agent, any task, any data; escalon classifies the archetype, generates a rubric, scores under a 30-seat council that calibrates the rubric on the fly, picks an evolving portfolio of optimizations from a library that grows by literature discovery, and returns a winner with traceable provenance for every decision.**

The original product pitch — *"you give us an agent, we tell you how to measure its success and improve it"* — is preserved verbatim. v1 collapsed that to "you pick one of three reference agents and we run a fixed pipeline." v2 honors the original.

## 2. What ships in v2 (scope)

### Non-negotiable (T1.1, the must-ship cell)

User describes an agent in natural language, pastes input data, gets an optimized agent back. End to end. No reference-agent fallback, no theatre.

### T1 (must-ship in 60h hackathon window)

Twelve cells across **4 inputs × 3 goals**. T1 covers 5 cells:

| Input ↓ / Goal → | optimize | compare | both |
|---|---|---|---|
| **intent** (NL describe) | **T1.1** ★ must-ship | **T1.2** | T2 |
| **agent** (spec JSON paste) | T2.1 | T2.2 | T2 |
| **agent** (Python code paste) | T3 | T3 | T3 |
| **codebase** (URL/path) | T3 | **T1.3** (rewire existing flow) | T3 |
| **task list** (typed/pasted) | T2.4 | **T1.4** | T2 |

T1.1 anchors the rest: every other cell shares the storage schema, eval stack, and viewer chrome with it.

### T2 (ship if T1 finishes, not cut)

Spec-paste loops, agent-as-fixture bake-offs, intent+both, tasks+optimize.

### T3 (deferred but not cut)

Code paste with sandboxed exec (Modal), codebase → extract representative agent, code/codebase + both, **D3 strategy synthesis** (LLM invents new strategies as code, validates in sandbox, persists to library).

### Explicit cuts (not in any tier this redesign)

- D3 strategy synthesis (research-grade; needs sandbox + code-gen validation)
- WCAG AAA, RTL, i18n
- File-watcher / proactive mode (already cut from earlier plans)
- Approve-and-commit-rubric-version flow (only the live in-loop rubric evolution ships)

## 3. Architecture changes vs v1

The v1 design (`docs/DESIGN.md`) is correct in its parts. Three things change at the seams:

1. **Intake is no longer hardcoded.** `_build_default_spec_for(agent_id)` and `_archetype_for(agent_id)` are removed. Spec, archetype, eval batch, rubric, models, strategy library, style examples — all read from per-loop JSON columns. The 3 reference agents remain as wizard "preview" buttons that pre-fill NL fields; they are not a runtime branch.

2. **The evaluator is now a pair, and it co-evolves.** AdaRubric Stage 1 still generates the criteria structure. Stage 2 grading is delegated to a 30-seat council. A drift detector compares per-criterion council voting against the same rubric judged by a single Sonnet (Stage 2 classic) on a calibration subsample. Drift triggers rubric mutation: gentle at layer boundaries (auto), radical on plateau (gated by user approval).

3. **The loop reflects and discovers between iterations.** Between layers, an LLM reflection step summarizes what was tried and proposes directions. On plateau or every Nth layer, a discovery agent uses Brave Search + Semantic Scholar + GitHub to find techniques others use for similar agent/failure profiles, evaluates source authority, and proposes new strategies for the meta-selector to compose with.

Diagram:

```
┌──────────────────────────────────────────────────────────────────────────┐
│                  /start  (unified wizard)                                │
│  Step 1: input (intent | agent JSON | codebase | task list)              │
│        × goal (optimize | compare | both)                                │
│  Step 2-4: branch by (input, goal); collect description, examples,       │
│            eval rows, models, budget, style anchors, toggles             │
└─────────────────────────────────────┬────────────────────────────────────┘
                                      ▼
                  POST /api/loops  or  POST /api/bakeoffs
                  (each request carries the fully resolved JSON;
                   the runtime never re-derives from agent_id)
                                      ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                  Pipeline (agent-agnostic)                               │
│                                                                          │
│  intake/spec_inference  ─►  AgentSpec(blocks, archetype, meta)           │
│                              persisted to loops.agent_spec_json          │
│                                                                          │
│  eval/rubric.generate   ─►  Rubric v0    (AdaRubric Stage 1, cached)    │
│                                                                          │
│  loop/engine.run_loop:                                                   │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │ baseline:    agent on batch (parallel)                          │   │
│   │              council scores per-criterion (30 seats × N dims)   │   │
│   │              rubric scores per-criterion (single Sonnet)        │   │
│   │              drift_check(council_means, rubric_means)           │   │
│   │              → if drift: evolve rubric, re-score baseline       │   │
│   ├─────────────────────────────────────────────────────────────────┤   │
│   │ for each layer (until budget exhausted):                        │   │
│   │   reflect()  ─► research note (D1)                              │   │
│   │   if plateau or Nth layer: discover()  ─► strategy proposals    │   │
│   │   meta_select(K=3, with composition)  ─► [pick₁, pick₂, pick₃]  │   │
│   │   asyncio.gather(apply + eval for each pick)                    │   │
│   │   council scores all K variants                                 │   │
│   │   drift_check on layer winners                                  │   │
│   │   if drift: evolve rubric (gentle), re-score spine              │   │
│   │   if plateau: pause, propose radical rubric, await user         │   │
│   │   accept best variant; persist all K to lineage                 │   │
│   └─────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────────┘
```

## 4. Component specs

### 4.1 Wizard (`escalon-web/src/routes/Start.tsx`)

**New unified entry at `/start`.** Two-axis picker on step 1 (input × goal). The existing `/loops/new` and `/bakeoff/new` routes stay as deep links for power users; `Start.tsx` is the front door.

**Top-level wizard structure:** step 0 is the two-axis picker (input × goal). Once selected, branches into a goal-specific 4-step interview wizard.

**Branch — (intent, optimize), the must-ship interview** (T1.1):

This is the canonical flow. Four steps, each elicits one specific kind of grounding signal. Skipping optional fields is allowed; the system warns when a recommended field is empty for a taste-sensitive task.

**Step 1 — Describe the agent.**
- Free-text textarea: *"describe the agent you want"* (required)
- Free-text textarea: *"what do you value most? (e.g. 'wordplay over puns', 'brevity', 'darkness without cruelty')"* (V-A, optional but encouraged)
- Reference-agent preview buttons (humor / coder / rag) — clicking prefills both fields with examples; does not branch runtime
- "Continue →" button validates description is non-empty

**Step 2 — Show what GOOD and BAD look like.**
- Two side-by-side textareas:
  - *"examples you like"* (paste 3+ outputs, one per blank line) — required for taste-sensitive; recommended for verifiable
  - *"examples you don't like"* (paste 0–5 counter-examples) — optional, sharpens the calibration spread
- Helper text: *"these become style anchors baked into the agent's prompt AND seeds for the rubric calibration in step 3."*
- The "examples you like" become `style_examples_json` (4C bake-in); "don't like" become initial γ¹-tier calibration anchors

**Step 3 — Calibrate the rubric.**
- System runs Stage 1 rubric generation as the user lands on the step (uses description + values text + good/bad examples). Spinner: "generating rubric…"
- Renders an editable rubric panel:
  - Per-criterion: editable name, editable description, editable weight (sums shown live, normalized to 1.0 on save)
  - "+ add criterion" / "− remove criterion" buttons
- Below the rubric: a calibration table seeded with 5–10 items (the user's good/bad examples already auto-scored at γ⁵/γ¹, plus 3–5 LLM-generated intermediate-quality items for each major scoring level the user hasn't anchored)
- Each calibration row: `(input, output, [editable per-criterion 1–5 score for each criterion in the rubric])` — L3-B per-criterion scoring
- User can edit criteria, edit scores, add new (input, output) pairs, delete rows
- "Re-derive rubric from my scores" button (V-C): given the user's calibration scores so far, re-run Stage 1 with calibration as evidence to refine criteria/weights. The user can iterate this loop until the rubric matches their intuition.
- "Continue →" gated on: ≥3 calibration items, ≥3 criteria, weights sum to ~1.0

**Step 4 — Input data + budget + confirm.**
- Input rows entry: *"input prompts the agent generates from"* — paste/type 5–20 prompts, one per line; or "+ add row" with optional `expected` field per row (for tasks with ground truth)
- Inferred Block prompt review (8B): editable textarea showing the system-prompt the spec-inference call produced. User can tweak.
- Advanced (collapsed by default): model override, max_tokens, temperature, scoring radio (`hybrid` / `council only` / `rubric only`), parallelism (`K=3 default` / `K=1 cheap`), discovery toggle (`every Nth=3 layer default` / `plateau-only` / `off`)
- Budget panel: cost cap, max iters, plateau patience
- "Start loop ▸" submits

**Branch — (intent, compare):** 4-step adapted for bake-off goal. Step 1 same. Step 2 elides style examples (no agent to anchor); instead asks "what does a good output look like for these tasks?" Step 3 same calibration UX but tasks are auto-proposed by LLM from description. Step 4 model picker instead of budget.

**Branch — (codebase, compare):** existing flow, rewired. Step 1 = repo URL. Step 2 = LLM-proposed task review. Step 3 calibration optional (skip → use council-only judgment with default rubric). Step 4 model picker + budget.

**Branch — (task list, compare):** Step 1 = paste tasks. Step 2 = optional ideal outputs per task. Step 3 calibration optional. Step 4 model picker + budget.

### 4.2 Spec + rubric inference (`src/escalon/intake/spec_inference.py`, new)

**Combined inference (single LLM call, structured output) covers both AgentSpec AND initial Rubric** so the wizard can land on Step 3 with criteria already proposed.

**Input:** `(description, values_text, good_examples, bad_examples, archetype_hint)`.
**Output:**

```json
{
  "spec": {
    "block_prompt": "...",
    "model": "openrouter/anthropic/claude-sonnet-4-5",
    "max_tokens": 80,
    "temperature": 0.7,
    "task_description": "..."
  },
  "rubric": {
    "criteria": [
      {"name": "wordplay", "description": "...", "weight": 0.3},
      {"name": "darkness", "description": "...", "weight": 0.25},
      ...
    ]
  },
  "calibration_seed_intermediates": [
    {"input": "...", "output": "..."},  // 3-5 LLM-generated items at varying quality
    ...
  ]
}
```

The LLM is instructed to:
- Bake good_examples into block_prompt as `EXAMPLES YOU LIKE (match this style):` section
- Use values_text + good_examples + bad_examples as evidence for criteria selection (V-A + V-C combined)
- Pick temperature/max_tokens/model from task heuristics (existing logic)
- Generate intermediate-quality calibration items so step 3 has a spread, not just γ⁵/γ¹ at the extremes

**Re-derive rubric from calibration** (V-C iteration in step 3): when user clicks the button, a second LLM call takes the calibration set as evidence and proposes refined criteria/weights. The system shows a diff modal (added/removed/edited criteria) for user approval before applying.

**Failure handling:** if either LLM call fails or returns invalid JSON, fall through to a templated default rubric + warning toast. Never block creation.

**Visible review (8B):** Step 4 always shows the final block_prompt as editable. The rubric is editable in Step 3.

### 4.2 Spec inference (`src/escalon/intake/spec_inference.py`, new)

**Input:** `(description: str, style_examples: list[str], goal: Literal["optimize"], task_hints: dict)`.
**Output:** `AgentSpec` with archetype forced to `"solo"` for T1.1 (multi-block paste lands in T2.1).

**Implementation:** one LLM call (Sonnet) with a strict structured-output schema:

```json
{
  "block_prompt": "You are a [...] who [...]. Constraints: [...]. Output format: [...].",
  "model": "openrouter/anthropic/claude-sonnet-4-5",
  "max_tokens": 80,
  "temperature": 0.7,
  "task_description": "Write a [...] given [...]"
}
```

The LLM is instructed to:
- Bake style_examples into the block_prompt as a `EXAMPLES YOU LIKE (match this style):` section, NOT as separate runtime context. Prompt-rewrite strategies are then free to mutate the rest of the prompt without clobbering the user's anchors. (Anchors are also stored separately on `spec.meta["style_examples"]` so the runner can re-inject them at every call if a future strategy strips them from `block.prompt`.)
- Pick `temperature` low (0.0-0.2) for verifiable tasks, high (0.7-0.9) for creative.
- Pick `max_tokens` from task type (caption ≤80, code ≤512, essay ≤1024).
- Pick `model` defaulting to Sonnet; suggest Haiku for simple/cheap, Opus for hard/creative when description warrants it.

**Visible review (8B):** the inferred `block_prompt` is shown as an editable textarea on the wizard's confirm screen. User can tweak before "start loop". Confirmed text is what gets persisted.

**Failure handling:** if the LLM call fails or returns invalid JSON, fall through to a templated default (`"You are an assistant that {description}. Produce the output:"`) and surface a warning toast. Never block creation.

### 4.3 Storage layer (`src/escalon/loop/`)

**Schema additions** to `loops` (idempotent ALTERs in `init_schema`):

| Column | Type | Use |
|---|---|---|
| `name` | TEXT | wizard-supplied loop name |
| `task_description` | TEXT | the user-facing task summary |
| `agent_spec_json` | TEXT | full AgentSpec via `dataclasses.asdict` |
| `eval_batch_json` | TEXT | manual rows (when `eval_source.kind=manual`) |
| `strategies_json` | TEXT | wizard-picked strategies (currently discarded) |
| `rubric_json` | TEXT | user-overridden rubric (currently discarded) |
| `models_json` | TEXT | per-role model overrides (currently discarded) |
| `style_examples_json` | TEXT | user's "examples I like" |
| `bad_examples_json` | TEXT | user's "examples I don't like" (γ¹ calibration seeds) |
| `values_text` | TEXT | free-text "what do you value?" (V-A) |
| `calibration_set_json` | TEXT | L3-B: list of `{input, output, scores: {criterion_name: 1-5}}` |

**New tables:**

```sql
CREATE TABLE rubric_versions (
    id TEXT PRIMARY KEY,                    -- short hash
    loop_id TEXT NOT NULL REFERENCES loops(id),
    parent_version_id TEXT REFERENCES rubric_versions(id),
    layer_introduced INTEGER NOT NULL,
    criteria_json TEXT NOT NULL,            -- {criteria: [{name, description, weight}, ...]}
    generated_from TEXT NOT NULL,           -- 'baseline' | 'gentle_drift' | 'radical_plateau' | 'user_edit'
    council_drift_summary_json TEXT,        -- per-criterion divergence stats at time of mutation
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE pending_directives (
    loop_id TEXT PRIMARY KEY REFERENCES loops(id),
    kind TEXT NOT NULL,                     -- 'await_rubric_approval' | 'await_strategy_approval'
    payload_json TEXT NOT NULL,
    expires_at TEXT NOT NULL,               -- timeout fallback (default loop pauses 10 min)
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE lineage_nodes ADD COLUMN rubric_version_id TEXT REFERENCES rubric_versions(id);
ALTER TABLE lineage_nodes ADD COLUMN council_metadata_json TEXT NOT NULL DEFAULT '{}';
```

**`load_loop_meta(conn, loop_id)`:** new helper returning the full row dict so `_run_real_pipeline` can resolve everything in one read.

**Backwards compatibility:** existing rows have `agent_spec_json IS NULL`; the pipeline falls back to the legacy reference-bootstrap path only when both `agent_spec_json IS NULL` AND `agent_id IN ('humor','coder','rag')`. Any other agent_id with NULL spec is an error (caught early in `create_loop`).

### 4.4 Generic solo runner (`src/escalon/agents/generic_solo.py`, new)

**`run_generic_solo(spec, input_row) -> Trace`:** registered under `agent_id = "solo_generic"`. Mirrors `humor_captioner`'s runner pattern (iterates `spec.blocks` so strategy-inserted critic/summarizer blocks work). Reads `input_row["input"]` as the user content; injects `spec.meta["style_examples"]` as a prepended "EXAMPLES YOU LIKE" section.

**`spec_to_dict / spec_from_dict`:** explicit AgentSpec ↔ JSON round-trip via `dataclasses.asdict` and manual reconstruction (AgentSpec is a dataclass, not pydantic).

T2.1 (multi-block paste) extends this with a `run_generic_pipeline` that supports user-defined block sequences. Out of scope for T1.1.

### 4.5 Council × Rubric hybrid evaluator (`src/escalon/eval/council.py`, `src/escalon/eval/rubric.py`)

**Default evaluator changes from `"rubric"` to `"hybrid"`** in `eval/factory.py`. Toggle path: wizard step 4 advanced section has a "scoring" radio: `hybrid (default)` / `council only` / `rubric only`.

**Hybrid scoring (per trace), with L3-B calibration anchoring:**

When a calibration set exists (loop's `calibration_set_json` non-empty), every council seat AND the rubric judge see calibration items as in-context anchors before scoring the new trace. The anchors are formatted as:

```
Here are examples the user already scored, on these criteria:

Example 1:
  input: <input>
  output: <output>
  scores: wordplay=4, darkness=5, brevity=3

Example 2:
  ...

Now score the new output relative to these anchors.
```

The calibration set is sampled (default: 5 most-extreme + 3 random intermediates, ≤8 anchors per call to keep prompt size bounded). When no calibration set exists, scoring falls back to anchorless judgment (current behavior).

1. **Council vote** (always-on by default, toggleable off): 30 seats × per-criterion JSON output. Each seat sees the trace + AdaRubric criteria descriptions + calibration anchors, returns `{criterion_name: 1-5, ...}`. Concurrency 12. Cost ~$0.003/trace anchorless, ~$0.005/trace with calibration.
2. **Rubric vote** (always-on by default, toggleable off): single Sonnet judge runs AdaRubric Stage 2 K×N grading. Same criteria, same trace, same anchors. Cost ~$0.04/trace anchorless, ~$0.05 with calibration.
3. **Aggregate**:
   - `council_per_criterion[c] = mean(seat_score[c] for seat in seats)` (also median, p10, p90, std, per-model means, outliers — already computed by `aggregate_council`)
   - `rubric_per_criterion[c] = s̃_c` from AdaRubric Stage 2 (recency-decayed weighted mean)
   - `final_per_criterion[c] = w_council * council_mean[c] + w_rubric * rubric_mean[c]` with default `w_council=0.7, w_rubric=0.3` (council is the bedrock; rubric is the cheap-fast structuring layer)
   - `final_score = Σ_c weight[c] · final_per_criterion[c]` (AdaRubric weights)
4. **DimensionAwareFilter** applies on `final_per_criterion` with `θ_j = 2.5`.
5. **Drift signal**: per-criterion `divergence[c] = abs(council_mean[c] - rubric_mean[c])`. Threshold default `δ = 0.6` (in 1-5 scale; ~12% of range).

**`_collect_eval_metadata` is removed** from `engine.py`. The hybrid evaluator returns per-criterion data inline; no second pass.

**Council seat prompt update** (`eval/council.py:_build_judge_prompt`): now passes the full rubric criteria list and asks for per-criterion JSON. `aggregate_council` returns `per_criterion: dict[str, float]` keys for each criterion plus the existing aggregate stats.

### 4.6 Rubric evolution (`src/escalon/eval/rubric.py`)

**Two triggers, one mutation engine.**

```python
def compute_drift(rubric_per_criterion, council_per_criterion) -> dict[str, float]:
    """Per-criterion absolute divergence in 1-5 scale."""

def has_persistent_drift(layer_traces, threshold=0.6, min_count=3) -> list[str]:
    """Return criterion names that drift > threshold across >= min_count traces in the layer."""

async def evolve_rubric_gentle(prev_rubric, drifted_criteria, council_rationales) -> Rubric:
    """T-layer-boundary mutation: rewrite drifted criterion descriptions + reweight."""
    # one LLM call per drifted criterion: "rubric rated X, council voted Y, here are
    # outlier seat rationales. Rewrite this criterion description to align with council reasoning.
    # Keep the criterion name (so per-criterion history remains comparable)."
    # Reweight via inverse-variance: tighter agreement → higher weight.

async def evolve_rubric_radical(prev_rubric, plateau_window, council_history, style_examples) -> Rubric:
    """T-plateau mutation: structural rewrite. May drop criteria, add new ones, swap judge model.
    Returns a proposal — engine pauses and gates on user approval before applying."""
    # one LLM call with the plateau window context, all variant outputs, all council rationales,
    # all style examples. Output: proposed new rubric (criteria + weights + judge model upgrade flag).
```

**Interaction with the council toggle:** if the user picks `rubric only` in the scoring radio, the drift detector has no signal — the only signal that *would* drift the rubric is council disagreement. In that mode, rubric evolution is disabled entirely (both gentle and radical), and the plateau trigger falls back to halting with `halt_reason='plateau'` as today. The wizard step 4 surfaces this: "rubric-only scoring disables evaluator co-evolution."

**Trigger flow in engine:**

```
After each layer's variants are scored:
  drifted = has_persistent_drift(layer.traces, threshold=δ)
  if drifted:
      new_rubric = await evolve_rubric_gentle(current_rubric, drifted, council_rationales)
      persist new rubric_version with parent=current and layer_introduced=current_layer
      re-score the spine (current best lineage path) under new rubric
      emit "rubric_evolved" event with diff
  if state.plateau_counter >= state.plateau_patience:
      proposal = await evolve_rubric_radical(...)
      persist pending_directive with kind='await_rubric_approval' and timeout=10min
      emit "rubric_radical_proposed" event with diff
      pause loop (real pause; see 4.9)
      wait for directive (approve / reject / edit / timeout)
      on approve: apply, re-score spine, plateau_counter=0, resume
      on edit: apply user-edited version, re-score spine, plateau_counter=0, resume
      on reject or timeout: halt with halt_reason='plateau_user_reject' or 'plateau_no_response'
```

**Rubric versioning semantics on the lineage tree:**

Every variant carries `rubric_version_id`. The viewer shows the version each variant was scored under. Cross-version comparisons are allowed but visually flagged. The current spine is always re-scored under the latest rubric so forward comparisons remain authoritative; off-spine variants stay frozen at their original version (no expensive re-score for losers).

### 4.7 Parallel layer engine (`src/escalon/loop/engine.py`)

**`meta_select_fn` returns `list[StrategyPick]`** (currently returns single `StrategyPick`). Default `K = 3` with `K = 1` toggle for cost-conscious mode (wizard "deep search off" or budget < $5).

**Per-layer flow:**

```python
state.iter_n += 1
parent = current_best
emit("iteration_start", {...})

reflection = await reflect(layer_history, parent, current_rubric)  # D1
emit("reflection_emitted", reflection)

if state.plateau_counter > 0 or (state.iter_n % discover_every == 0):
    proposals = await discover(diagnosis, archetype, task_description, ...)  # D2
    for p in proposals: emit("strategy_proposed", p)
    # User-gated injection on plateau; auto-injection on Nth-layer path
    library_extension = await inject_proposals(proposals, gated=state.plateau_counter > 0)
    cfg.strategy_library = current_library + library_extension

diagnosis = await diagnose_fn(parent, lineage.traces_of(parent))
emit("diagnosis_done", diagnosis)

picks = await meta_select_fn(  # returns K composed picks
    arch=parent.arch_profile, diagnosis=diagnosis, rubric=current_rubric,
    library=cfg.strategy_library, local_history=lineage.failures_for(parent),
    reflection=reflection, max_picks=K, allow_composition=True,
)
if not picks:
    state.plateau_counter += 1
    continue

# Build + score K variants concurrently
async def _build_and_score(pick):
    variant = await apply_strategy_fn(parent, pick, lineage.worst_traces_of(parent, k=5), current_rubric)
    if lineage.has_canonical(variant):
        emit("variant_rejected", {"reason": "duplicate"})
        return None
    emit("variant_built", {"id": variant.id, "strategy": pick.strategy})
    traces, score, council_meta = await eval_fn_hybrid(variant.spec, cfg.eval_batch)
    variant.score = score
    variant.council_metadata = council_meta
    emit("variant_scored", {"id": variant.id, "score": score, "delta": score - parent.score})
    return (variant, traces, pick)

results = await asyncio.gather(*(_build_and_score(p) for p in picks))
results = [r for r in results if r is not None]

# Drift check across layer winners
council_per_crit = aggregate(r[1] for r in results)
rubric_per_crit  = aggregate_rubric_only(r[1] for r in results)
drifted = has_persistent_drift(...)
if drifted:
    current_rubric = await evolve_rubric_gentle(current_rubric, drifted, council_rationales)
    persist new rubric version; re-score spine; emit rubric_evolved

# Pick winner
winner = max(results, key=lambda r: r[0].score)
delta = winner[0].score - current_best.score

if delta > cfg.accept_threshold:
    spot_check (existing logic)
    if ok:
        current_best = winner[0]
        lineage.advance_spine(winner[0].id)
        state.plateau_counter = 0
        emit("variant_accepted", {...})
        emit("layer_advanced", {...})
    else:
        emit("regression_detected", ...)
        state.plateau_counter += 1
else:
    state.plateau_counter += 1

# Plateau gate
if state.plateau_counter >= cfg.budget.plateau_patience:
    proposal = await evolve_rubric_radical(...)
    persist pending directive; pause; await approval (see 4.9)
```

**Inner batch parallelization** (`real_pipeline.py`): swap `for row in batch:` to `await asyncio.gather(...)` gated by `ESCALON_LLM_CONCURRENCY` (default 8). Single biggest wall-clock win (5-10× on typical batches).

### 4.8 Strategy composition (`src/escalon/introspect/selector.py`)

**Selector output extends from `StrategyPick` to `ComposedPick`:**

```python
class ComposedPick(BaseModel):
    plan: list[AtomicMove]   # 1+ atomic moves applied in order
    composition_rationale: str
    expected_gain: float

class AtomicMove(BaseModel):
    strategy: str            # name from library
    target: str              # block id
    hyperparams: dict[str, Any] = {}   # auto-tuned per pick (e.g. self_consistency_n=5)
```

A `plan` of length 1 is the existing atomic case (backwards compatible). Length >1 chains: e.g. `[critic-insert(target=block0), self-refine(target=block0, max_iters=2)]` applies critic-insert THEN self-refine to the same block.

**`apply_composed` (new in `loop/strategy_adapter.py`):** iterates the plan, each move mutating the running `AgentSpec`. The variant's `id` is `hash(parent_id, plan)`. Build errors abort the whole plan (no partial application).

**Hyperparam auto-tuning:** the meta-selector LLM is prompted with current hyperparam ranges (`self_consistency_n ∈ [3,5,7]`, `self_refine_max_iters ∈ [1,2,3,4]`) and picks a value as part of `AtomicMove.hyperparams`. The runner reads these from `block.meta` (existing pattern).

**Library catalog grows over time** via D2 discovery proposals (4.10). Library is per-loop, not global, until D3.

### 4.9 Real pause/resume (`src/escalon/loop/background.py`, `src/escalon/loop/engine.py`)

Current `pause_loop` and `resume_loop` are no-ops that emit events. v2 makes them real.

**Mechanism:** the engine checks `state.is_paused` at iteration boundaries (after `variant_accepted` or before `meta_select_fn`). If paused, it `await`s an `asyncio.Event` that the directive endpoint sets. Cancellation still works through `asyncio.CancelledError`.

**`pending_directives` table** is the source of truth for paused state; the engine polls it on resume to learn what was approved/rejected/edited.

**Timeout fallback:** if `expires_at` passes with no directive, the engine halts with `halt_reason='plateau_no_response'`. Default 10 minutes; configurable per loop.

**Buttons in viewer wired:** `pause` / `resume` calls flip `state.is_paused` via the engine's event flag. `halt` cancels the asyncio task as today.

### 4.10 Reflection + Discovery (`src/escalon/loop/reflect.py`, `src/escalon/loop/discover.py`, both new)

**D1 — `reflect(layer_history, parent, rubric) -> ReflectionNote`:**

One LLM call (Sonnet). Input: prior layer's variants, scores, accepted/rejected status, diagnosis history, current rubric, council outlier rationales. Output:

```python
class ReflectionNote(BaseModel):
    summary: str                       # 2-3 sentences: what just happened
    learned: list[str]                 # 2-3 bullet observations
    suggested_directions: list[str]    # 2-4 strategy hints (free-text, fed to meta-selector)
```

The reflection is a free-text augmentation passed to the meta-selector's prompt as additional context. It does not constrain the selector's output; it only nudges.

**D2 — `discover(diagnosis, archetype, task_description, prior_proposals) -> list[StrategyProposal]`:**

Tool-equipped LLM (Sonnet). Tools provided via `src/escalon/tools.py` (new):

| Tool | Backend | Cost |
|---|---|---|
| `web_search(query, n=5)` | Brave Search API (free tier 2000/mo) | $0 in tier |
| `arxiv_search(query, n=5)` | Semantic Scholar Graph API | free |
| `paper_metadata(id)` | Semantic Scholar | free, returns citations + venue + recency |
| `github_code_search(query, n=5)` | GitHub Code Search | free, 5000/hr authenticated |
| `fetch_url(url)` | direct (Exa/Tavily fallback if needed) | free |

Discovery loop:

1. LLM forms 2-3 search queries based on diagnosis (e.g. failure mode "RF-13 anchoring bias" + archetype "solo creative" → query "anchoring bias mitigation creative LLM generation").
2. Calls tools in parallel; collects findings.
3. For each finding: `evaluate_authority(finding) -> AuthorityScore` — citation count, venue tier (top conf > workshop > preprint > blog), recency decay (5y half-life), replication signal (papers-with-code link presence).
4. Filters to top-3 high-authority findings.
5. For each top finding: LLM call to translate the technique into a `StrategyProposal`:

```python
class StrategyProposal(BaseModel):
    name: str                          # short snake_case
    description: str                   # one paragraph
    source_urls: list[str]             # citations
    authority_score: float             # 0..1
    estimated_effort: Literal["atomic", "composed", "novel-code"]
    pseudocode: str                    # for atomic/composed: how to express in existing strategy library
                                       # for novel-code: D3-territory, currently flagged "deferred"
```

`StrategyProposal.estimated_effort = "atomic"` or `"composed"` proposals can be auto-injected (T-layer trigger) or user-gated (T-plateau trigger). `"novel-code"` proposals are recorded as research notes only (D3 deferred).

**Triggers:**

| Trigger | What runs | Gate |
|---|---|---|
| Every Nth layer (default N=3) | D1 reflection + D2 discovery | auto-inject atomic/composed proposals |
| T-plateau | D1 reflection + D2 discovery | user approval required for any proposal injection |
| User directive `research X` | D2 discovery | user picks which findings to act on |

**Cost realism (5-layer demo):**
- 5× D1: $0.10
- ~2× D2 (one mid-loop, one on plateau): $1-2
- Existing pipeline + council + rubric: $15-18
- Total per demo run: $16-20

### 4.11 Frontend (`escalon-web/`)

**New files:**
- `src/routes/Start.tsx` — unified wizard with two-axis picker
- `src/components/wizard/IntentInput.tsx` — describe agent + style examples + reference preview buttons
- `src/components/wizard/ManualEvalRows.tsx` — paste/type input rows; helper text "input prompts the agent generates from"
- `src/components/wizard/SpecReview.tsx` — editable inferred block_prompt before "start loop" (8B)
- `src/components/wizard/ModelPicker.tsx` — multi-select for compare/bake-off goal
- `src/components/wizard/TaskListInput.tsx` — paste/type task list for compare goal

**Modified files:**
- `src/routes/LoopViewer.tsx`:
  - dynamic `target` block list from `agent_spec_json.blocks[].id` (currently hardcoded `["planner","coder","tester","captioner","react_agent"]`)
  - new rail section: "research notes" — D1 reflections per layer, D2 findings with authority scores, accept/reject for proposals
  - new rail section: "rubric" — current version + drift bars + version history
  - plateau modal: rubric-radical-proposal diff + 3 buttons (approve / reject / edit)
  - real pause/resume buttons (stop being theatre)
- `src/routes/NewLoop.tsx`: deprecated soft (still works, but `Start.tsx` becomes the front door); the manual-eval and rubric-override fields finally do something
- `src/lib/types.ts`: extend `AgentSource.describe` with `block_prompt` + `style_examples`; extend `EvalSource.manual` UI; new event kinds (`reflection_emitted`, `discovery_*`, `rubric_evolved`, `rubric_radical_proposed`, `strategy_proposed`); new directive kinds (`approve_rubric`, `reject_rubric`, `edit_rubric`, `approve_strategy`)
- `src/lib/api.ts`: corresponding endpoint additions for directives

### 4.12 API surface additions

```
POST   /api/loops/{loop_id}/directive       (existing; new directive kinds)
POST   /api/loops/{loop_id}/rubric/edit     (user edit during plateau)
GET    /api/loops/{loop_id}/rubric/versions (history)
GET    /api/loops/{loop_id}/blocks          (dynamic block list for viewer)

POST   /api/bakeoffs                        (existing; relax repo_url XOR repo_path
                                             constraint to allow `task_list` source)
```

`POST /api/bakeoffs` body gains `source: "codebase" | "task_list" | "intent"` discriminator. `source=task_list` carries `tasks: list[BakeoffTask]` directly. `source=intent` carries `description: str` and triggers an LLM step to expand to a task list (mirrors the loops `intent` path).

## 5. Data flow examples

### Example A — T1.1 (intent + optimize, the dark-humor scenario)

```
1. /start: pick (input=intent, goal=optimize)
2. Step 1 — describe:
     description = "I want an agent that writes funny dark humor jokes"
     values_text = "wordplay over puns, darkness without cruelty, brevity"
3. Step 2 — examples:
     liked = [user pastes 3-4 jokes they like]
     disliked = [user pastes 1-2 they hate]
4. Step 3 — calibrate:
     System runs combined inference → proposes Rubric v0
       criteria: [wordplay (w=0.30), darkness (w=0.25), brevity (w=0.20), surprise (w=0.25)]
     Calibration table seeded: 4 user-liked at γ⁵, 2 user-disliked at γ¹, 4 LLM-generated intermediates
     User edits a criterion description ("brevity" → "tight, no wasted setup")
     User scores intermediates per-criterion: e.g. {wordplay: 3, darkness: 4, brevity: 5, surprise: 2}
     User clicks "re-derive rubric from my scores" → V-C iteration → criteria refined → user accepts diff
5. Step 4 — input + budget:
     input rows = ["programmers and coffee", "dating apps", "deadline anxiety", ...]
     reviews inferred block_prompt; tweaks one phrase
     advanced: hybrid scoring on, parallel K=3, discovery every 3rd layer
     budget: $20 cap, 30 max iters, plateau patience 3
6. Submit → POST /api/loops with source.kind=describe + style_examples + bad_examples + values_text + calibration_set + manual rows
7. Backend:
   a. Steps 1+2 already produced spec + Rubric v0 + calibration seeds (combined inference call)
   b. Step 3 calibration set finalized + Rubric v0 finalized after user edits + V-C iteration
   c. Step 4: user reviewed block_prompt, tweaked one phrase
   d. Loop persists: agent_spec_json, eval_batch_json, style_examples_json, bad_examples_json,
      values_text, calibration_set_json, rubric_versions[v0]
   e. _run_real_pipeline:
      - baseline: agent on 20 rows (parallel) → council + rubric per-criterion (calibration-anchored)
      - drift check: council means {wordplay: 3.4, surprise: 3.1}; rubric means {wordplay: 4.1, surprise: 4.2}
        Drift on "wordplay" (Δ=0.7) and "surprise" (Δ=1.1) → evolve gentle
        → Rubric v1 (rewrites "surprise" description with council outliers' rationales citing
          user's calibration item that scored 2 because punchline was telegraphed)
      - re-score baseline under v1 → emits rubric_evolved with diff
      - Layer 1: reflect → meta-select 3 picks → asyncio.gather build+score
        - pick 1: prompt-rewrite(target=block0)
        - pick 2: critic-insert(target=block0)
        - pick 3: composed [self-refine(target=block0, max_iters=2)]
        - winner: pick 2 (+0.18) → spine advances → emit layer_advanced
      - Layer 2: similar; plateau counter still 0
      - Layer 3: D2 discovery fires (Nth-layer trigger)
        - searches "humor evaluation rubric anchoring", "style transfer creative writing LLM"
        - finds Hessel et al. 2406.10522 (NY-captions paper, already in our papers/) and a Sakana blog
        - authority scores: 0.82 and 0.45
        - LLM proposes new strategy "evo-style-mutate" (composed)
        - auto-injected into library
        - meta-select picks include the new one; one of K=3 tries it → wins → spine advances
      - Layer 4: plateau (no improvement) → counter goes to 3 → trigger radical
        - evolve_rubric_radical proposes: drop "economy", add "darkness_calibration", upgrade judge to Opus
        - emits rubric_radical_proposed with diff
        - engine pauses
        - viewer shows modal: approve/reject/edit
        - user clicks approve → directive submitted → engine resumes with new rubric → re-scores spine
      - Loop continues until budget exhausts → halt_reason=budget_cost
8. /loops/:id viewer shows: lineage tree (branching at every layer), research notes rail, rubric version history, council histogram per cell, calibration anchors used per scoring decision.
9. POST /api/loops/{id}/result → returns winner spec, full provenance, total cost.
```

### Example B — T1.4 (task list + compare)

```
1. /start: pick (input=task_list, goal=compare)
2. Step 2: paste tasks (one per line):
   - "Write a Python function that flattens a nested list"
   - "Summarize a Wikipedia article in 3 bullets"
   - "Generate a regex for matching valid email addresses"
3. Step 3: model picker (multi-select):
   - openai/gpt-4o-mini ($)
   - anthropic/claude-haiku-4.5 ($)
   - anthropic/claude-sonnet-4-5 ($$$)
   - meta-llama/llama-3.3-70b-instruct ($)
   - google/gemini-2.5-flash ($)
4. Step 4: budget $30, evaluator=hybrid (council always on)
5. Submit → POST /api/bakeoffs with source=task_list
6. Backend creates bake-off with the 3 user tasks × 5 models = 15 cells
7. Each cell: model executes task → council scores per-criterion → matrix updates live
8. /bakeoff/:id heatmap shows winner per task; cell modal shows council histogram and outliers
```

## 6. Paper alignment

Every paper currently cited in `docs/DESIGN.md` keeps its role. Three additions become first-class:

| Paper | Existing role | v2 addition |
|---|---|---|
| AdaRubric (2603.21362) | rubric gen, K×N grading, DimAware filter | Stage 1 now mutable; Stage 2 grading shared with council |
| PoLL (2404.18796) | judge panel framing | generalized to 30-seat cross-family council |
| MT-Bench (2306.05685) | position-swap on pairwise tournament | unchanged |
| ArenaRL (2601.06487) | tournament ranking | unchanged |
| JudgeFlow (2601.07477) | block-blame on multi-block agents | unchanged; degenerate case for solo handled |
| Architecture-Aware (2601.19583) | archetype taxonomy | unchanged |
| SBC (2601.22208) | failure-mode classifier | unchanged; rationale outputs feed rubric evolution |
| CASTER (2601.19793) | related work / differentiation | unchanged |
| Self-Consistency (2203.11171) | strategy | hyperparam auto-tuning new |
| Self-Refine (2303.17651) | strategy | hyperparam auto-tuning new |
| RECOMP (2310.04408) | strategy | unchanged |
| OPRO (2309.03409) | prompt-rewrite ancestor | unchanged |
| **MCE (2601.21557)** | (cited but unused) | **first-class anchor for evaluator co-evolution** |
| **AlphaEvolve (2024)** | (in README only as naming nod) | **first-class anchor for D2 discovery + D3 future synthesis** |
| **Voyager (2305.16291)** | not cited | **anchor for open-ended skill/strategy discovery** |
| **AI Scientist (2408.06292)** | not cited | **anchor for the research-loop framing** |
| **Self-Discover (2402.03620)** | not cited | **anchor for in-loop strategy synthesis (D3 future)** |

Reading list (`docs/reading_list.md`) gets updated with the 4 new entries.

## 7. Build order (cell-by-cell, test, advance)

User policy: build incrementally, test, advance. Order:

1. **Step 1 — backend custom path foundation** (storage migrations including `calibration_set_json` / `bad_examples_json` / `values_text`, generic_solo runner, custom path in `_run_real_pipeline`). Curl-testable.
2. **Step 2 — combined spec + rubric inference** (`intake/spec_inference.py` returning AgentSpec + Rubric + calibration intermediates in one LLM call). Curl-testable.
3. **Step 3 — hybrid evaluator with calibration anchoring** (council per-criterion JSON, calibration anchors injected into seat prompts, drift detection, factory default). Curl-testable.
4. **Step 4 — rubric evolution gentle** (T-layer-boundary trigger, rubric_versions table, `evolve_rubric_gentle`). Curl-testable.
5. **Step 5 — parallel layers** (5B, batch parallelization in real_eval_fn, ComposedPick, K-pick selector). Curl-testable.
6. **Step 6 — D1 reflection** (reflect.py, engine integration). Curl-testable.
7. **Step 7 — real pause/resume** (asyncio.Event, pending_directives table, engine pause points).
8. **Step 8 — rubric evolution radical** (T-plateau trigger, evolve_rubric_radical, directive flow).
9. **Step 9 — D2 discovery** (tools.py with Brave/SS/GH, discover.py, authority scoring, proposal injection).
10. **Step 10 — frontend Start.tsx 4-step interview** (Step 1 describe + values, Step 2 examples, Step 3 calibrate with editable rubric + L3-B scoring table + V-C re-derive button, Step 4 input rows + budget + 8B review). T1.1 click-through working end-to-end.
11. **Step 11 — frontend rails** (research notes, rubric panel with version diff history, plateau modal, dynamic targets, calibration anchor inspector on each scored cell).
12. **Step 12 — bake-off NL/task-list entry** (T1.4 + T1.2 + T1.3 wiring).
13. **Step 13 — T2 cells** as time permits.

Each step has a curl/pytest gate before moving to the next. User tests, advises, advance.

## 8. Risks

**R1 — Rubric mutation makes scores incomparable across versions.** Mitigated by: (a) re-scoring the spine under every new version, (b) flagging cross-version comparisons in the viewer, (c) freezing off-spine variants at their original version (no expensive re-score).

**R2 — Spec inference produces a bad block prompt.** Mitigated by 8B's editable review step. Worst case: user notices the bad prompt on the review screen and fixes it. Failsafe: templated default if the LLM call fails.

**R3 — Discovery returns garbage findings.** Mitigated by authority-score filter (citation + venue + recency + replication). Worst case: low-authority proposals get gated by user approval at T-plateau; auto-injection at Nth layer is allowed only for high-authority composed proposals.

**R4 — Council is too slow / too expensive.** Mitigated by: cheap-model roster (10 models, all sub-cent per call), concurrency 12, max-cost gate ($0.10/eval already in `CouncilConfig`), runtime toggle to council-off if user wants.

**R5 — Real pause/resume + asyncio cancellation interactions.** Mitigated by isolating pause to a checked-at-iteration-boundaries flag; cancellation still uses `asyncio.CancelledError`. The two paths don't intersect.

**R6 — Parallel K=3 layers cost 3× per layer.** Mitigated by K=1 toggle for cost-conscious mode and explicit cost preview in wizard step 4 ("estimated cost: $X for K=3, $Y for K=1").

**R7 — Tavily/Brave rate limits during demo.** Mitigated by: free tier of Brave covers 2000 searches/month; demo run uses ~5; 99.9th percentile demo activity stays in free tier. Fallback: Tavily as paid backup if Brave outage.

**R8 — User abandons plateau modal.** Mitigated by 10-minute default timeout → halt with `halt_reason='plateau_no_response'`. Configurable per loop.

**R9 — Strategy composition produces invalid plans (e.g. critic-insert then context-compress with conflicting block insertions).** Mitigated by: composition-validator in `apply_composed` that catches BuildError early; whole-plan-or-nothing semantics; emit `variant_build_failed` with the specific conflict.

## 9. What's NOT in v2

- **D3 strategy synthesis** (LLM invents new strategy code, validates in Modal sandbox, persists). Research-grade; deferred.
- **Code-paste agent input** with sandboxed exec.
- **Codebase → extract representative agent** (semantically speculative).
- **Per-loop user feedback E4 anchors** (user marks variants good/bad mid-flight). Style examples bake-in (4C) is a static start-of-loop version of this; live feedback is a follow-up.
- **GitHub App / Web service** beyond the local FastAPI + Vite shell.
- **Multi-tenant auth / sharing of loops.**
- **MCP server extension for live discovery / synthesis.** The existing `escalon-mcp` keeps its 10 tools; D2/D3 are local for now.
- **Persistent strategy library across sessions.** Discovery proposals live for the loop only; D3 would persist them across loops.

## 10. Definition of done (for the must-ship cell T1.1)

A user can:

1. Open `/start`. Pick (intent, optimize).
2. **Step 1 — describe.** Type description; type free-text "what I value" (V-A). Optionally click a reference-preview button to prefill (no runtime branching).
3. **Step 2 — examples.** Paste 3+ outputs they like, optionally 0–5 they don't like.
4. **Step 3 — calibrate.** System auto-generates a rubric from steps 1–2. User edits criteria / weights. System auto-fills 5–10 calibration items (the user's good/bad examples + LLM-generated intermediates). User scores per-criterion (L3-B). User clicks "re-derive rubric from my scores" once or twice (V-C iteration) until the rubric matches their intuition.
5. **Step 4 — input + budget.** Paste 5–20 input rows. Review and edit the inferred block prompt (8B). Set budget. Click start.
6. **Run.** Watch live via SSE: baseline scored with calibration-anchored hybrid evaluator, council histogram visible per cell, rubric-evolved diff inline at layer boundaries, K=3 branching variants on the lineage tree, reflection notes in the rail, discovery findings with authority scores when triggered, on plateau a modal with a radical rubric proposal — approve it, watch the loop resume and converge.
7. **Result.** Winner spec (the actual optimized prompt), full lineage tree with rubric-version stamps, every decision traceable to its inputs (calibration anchors → judge votes → criterion scores → selector pick → variant → outcome).

No reference-to-runtime hardcoding anywhere. The pipeline ran on a user-described agent the system had never seen, scored against criteria the user calibrated themselves. Every paper cited above has a code path it actually drives, not just a `# see arxiv:...` comment.

When that flow works for an agent that's nothing like humor / coder / rag, T1.1 is done.
