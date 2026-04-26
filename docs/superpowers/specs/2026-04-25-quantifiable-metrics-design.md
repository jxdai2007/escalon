# Quantifiable Metrics — Design Spec

**Date:** 2026-04-25
**Author:** brainstorming session, jxdai
**Status:** approved (pre-plan)

## 1 · Motivation

Hackathon judges look for grounded, quantifiable evidence that gamma's optimizations work — not vibes, not hype. The rubric score and the eval agent's verdict are necessary but insufficient: they measure quality of *output*, not efficiency of *getting there*. Judges want metrics they recognize from the agent-eval literature (SWE-Bench, AgentBench, HELM, MT-Bench, DSPy compile reports).

A second constraint: the user is already information-saturated. New metrics must consolidate, not pile on. One canonical 5-atom set, surfaced in three contexts (banner / per-iter / bakeoff), beats five different metric panels.

## 2 · The 5 atoms

Every surface uses the same atomic metrics. No invented composites. All grounded in published agent benchmarks.

| Atom | Unit | Source benchmark precedent |
|------|------|----------------------------|
| **score** | μ ± 95% CI | DSPy compile, HELM, MT-Bench, RubricEvaluator |
| **tokens** | total in + out | universal; SWE-Bench, AgentBench, HELM efficiency |
| **cost** | USD | OpenAI evals, Arena cost-aware leaderboards |
| **latency** | p50 / p95 ms | HELM efficiency, real-time UX benchmarks |
| **turns** | LLM calls per task example | AgentBench, WebArena, SWE-Bench (steps/actions) |

Reasoning tokens (Anthropic extended-thinking, OpenAI o1 `reasoning_tokens`, Gemini 2.5 thinking) are tracked per call but kept off the headline banner — surfaced in drill-down + bakeoff detail. Tool-call count is tracked as a subset of turns (`turns_with_tool_use`).

## 3 · Three surfaces, same atoms

### 3.1 Always-visible banner — winner vs original agent

Sits at the top of `/loops/[id]`. Persistent across tabs of that loop. Reads:

```
SCORE μ ±CI    TOKENS μ      COST       LATENCY p50    TURNS μ
0.696 ±0.04    12.4k σ 1.1k  $0.83      3.2s p95 8.1s  4.1
Δ +0.146       Δ −41%        Δ −38%     Δ −22%         Δ −27%
N=20 bootstrap                                          (vs original)
```

Baseline = the original dropped-in agent run on the same eval batch with no strategies applied — that's the L0 lineage node ("eager baseline"). Winner = current best lineage node by score (ties → lower tokens).

### 3.2 Per-iter inline strip — LoopViewer lineage timeline

Atoms shown right-aligned per lineage row. Δ shown vs *previous iter* (compounding). Format:

```
L0           baseline · original                  0.550   21.0k     $1.34   4.1s   5.6
L1           prompt-rewrite · skeptic-add         0.612 +.06   16.8k −20%   …
L2 ★         tool-prune + few-shot                0.696 +.08   12.4k −26%   …
```

Reuses existing lineage row layout. No new top-of-page panel competing with it.

### 3.3 Bakeoff results table — controlled experiment

Same agent + same eval items + same per-item token cap → models vary. Single-shot today, matches existing `OpenRouterExecutor`.

```
budget 5k tok / item · n 20 items · agent held constant

MODEL              SCORE μ ±CI   TOK USED   CAP HIT   $ COST   LATENCY p50   SCORE/1k TOK
★ sonnet-4-6       0.71 ±.04     3.8k       0%        $0.041   2.9s          0.187
  opus-4-7         0.74 ±.05     4.2k       5%        $0.105   5.1s          0.176
  haiku-4-5        0.61 ±.04     4.8k       15%       $0.009   1.4s          0.127
  gemini-2.5-flash 0.58 ±.05     5.0k       25%       $0.003   1.2s          0.116
```

★ winner = highest score within cap; ties broken by lower `tokens_used`. `cap_hit_pct` flags truncation pressure (15%, 25% above are warnings — cap may be too tight for that model).

`score_per_1k_tok` is the only derived efficiency atom — universal, provider-agnostic, paper-grade.

## 4 · Architecture

### 4.1 Data flow

```
LLM call (eval/client.py)
  └─ extracts: tokens_in, tokens_out, reasoning_tokens, latency_ms, cost_usd
       │
       ▼
TraceStep (already has tokens_in/out; ADD reasoning_tokens, latency_ms)
       │
       ▼
Trace.steps  →  turns = len(steps); tool_turns = #steps with meta.tool_use
       │
       ▼
RubricResult per sample  →  per_sample_scores (already exists)
       │
       ▼
Lineage node aggregator (NEW)
  └─ μ, σ, bootstrap CI on score
  └─ μ tokens, total cost, p50/p95 latency, μ turns across N samples
       │
       ▼
lineage_nodes table (ADD columns)
       │
       ▼
GET /loops/{id}/metrics  →  banner + per-iter + bakeoff JSON
```

### 4.2 Schema migration — `lineage_nodes`

Add columns (all nullable until backfilled):

```sql
ALTER TABLE lineage_nodes ADD COLUMN tokens_in_total INTEGER;
ALTER TABLE lineage_nodes ADD COLUMN tokens_out_total INTEGER;
ALTER TABLE lineage_nodes ADD COLUMN reasoning_tokens_total INTEGER;
ALTER TABLE lineage_nodes ADD COLUMN cost_usd REAL;
ALTER TABLE lineage_nodes ADD COLUMN latency_ms_p50 INTEGER;
ALTER TABLE lineage_nodes ADD COLUMN latency_ms_p95 INTEGER;
ALTER TABLE lineage_nodes ADD COLUMN turns_avg REAL;
ALTER TABLE lineage_nodes ADD COLUMN tool_turns_avg REAL;
ALTER TABLE lineage_nodes ADD COLUMN n_samples INTEGER;
ALTER TABLE lineage_nodes ADD COLUMN score_ci_low REAL;
ALTER TABLE lineage_nodes ADD COLUMN score_ci_high REAL;
ALTER TABLE lineage_nodes ADD COLUMN score_std REAL;
```

### 4.3 Schema migration — `bakeoff_results`

Add to `BakeoffResult`:

```python
class BakeoffResult(BaseModel):
    # existing fields…
    tokens_in: int = 0          # NEW — model under test
    tokens_out: int = 0         # NEW
    reasoning_tokens: int = 0   # NEW
    model_cost_usd: float = 0.0 # NEW (existing cost_usd is evaluator's)
    cap_hit_pct: float = 0.0    # NEW (= tokens_out / budget_per_item_tokens)
    score_per_1k_tok: float = 0.0  # NEW (derived; persist for sortability)
```

Add to `Bakeoff`:

```python
class Bakeoff(BaseModel):
    # existing fields…
    budget_per_item_tokens: int = 2048  # NEW; promotes existing magic number
```

## 5 · Backend instrumentation

### 5.1 Capture reasoning tokens — `eval/client.py`

Anthropic responses include `usage.cache_creation_input_tokens` and (with extended thinking enabled) thinking blocks; OpenAI o1 / o3 returns `usage.completion_tokens_details.reasoning_tokens`; Gemini 2.5 thinking returns `usage_metadata.thoughts_token_count`. The extraction at `eval/client.py:157-170` currently reads only `input_tokens` / `output_tokens`. Extend to extract reasoning tokens per provider:

```python
reasoning_tokens = (
    getattr(getattr(u, "completion_tokens_details", None), "reasoning_tokens", None)
    or getattr(u, "thoughts_token_count", None)
    or _extract_thinking_blocks(resp)  # Anthropic
    or 0
)
```

Add `reasoning_tokens` parameter to `CostMeter.record()` and a new bucket. Reasoning tokens are billed as output tokens by all current providers — keep cost computation correct.

### 5.2 Capture latency per LLM call

Already done in `eval/rubric.py:255` and `eval/council.py:396` (per-evaluator-call latency). Need same for **agent execution** path — wrap the LLM call in `run_block` (or wherever the runner invokes the model) with `time.perf_counter()` boundaries; attach `latency_ms` to `TraceStep`.

### 5.3 Add fields to `TraceStep`

```python
@dataclass
class TraceStep:
    # existing
    block_id: str
    block_name: str
    input_summary: str
    output: str
    tokens_in: int = 0
    tokens_out: int = 0
    # NEW
    reasoning_tokens: int = 0
    latency_ms: int = 0
    meta: dict[str, Any] = field(default_factory=dict)  # already exists; tool_use flag goes here
```

### 5.4 Lineage-node aggregation

New module `src/gamma/loop/metrics.py`:

```python
def aggregate_lineage_metrics(traces: list[Trace], per_sample_scores: list[float]) -> LineageMetrics:
    """
    Aggregates a lineage variant's per-sample traces into 5-atom summary.
    Bootstrap 95% CI on score (1k resamples, percentile interval).
    """
```

Called by the engine at the point a lineage node is finalized — before `storage.insert_lineage_node(...)`.

### 5.5 Eager baseline

`engine.py` currently starts at L1 (first variant). New behaviour: at loop start, evaluate the original `AgentSpec` on the eval batch with no strategy, persist as `lineage_nodes[parent=null, layer=0, strategy=null]`. All subsequent Δ% in the banner reference this node.

### 5.6 Bakeoff fixes — `bakeoff/runner.py`

`OpenRouterExecutor.run()` currently returns just `chat.content` and discards `chat.tokens_in`, `chat.tokens_out`, `chat.cost_usd`. Change signature to return a result struct, propagate to `BakeoffResult`. Compute `cap_hit_pct = tokens_out / budget_per_item_tokens`. Compute `score_per_1k_tok = score / (tokens_used / 1000)`.

Promote `max_tokens=2048` magic number in `OpenRouterExecutor.run()` (line 131) to read from `Bakeoff.budget_per_item_tokens` passed into `run_bakeoff`.

## 6 · API

### 6.1 `GET /loops/{id}/metrics` (NEW)

Returns banner-ready aggregates for one loop:

```jsonc
{
  "baseline": { "lineage_node_id": "...", "atoms": { ... } },
  "winner":   { "lineage_node_id": "...", "atoms": { ... } },
  "atoms": {
    "score":   { "mu": 0.696, "ci_low": 0.66, "ci_high": 0.73, "n": 20, "delta_abs": 0.146, "delta_pct": 0.265 },
    "tokens":  { "mu": 12400, "sigma": 1100, "delta_abs": -8600, "delta_pct": -0.41 },
    "cost":    { "mu": 0.83, "delta_pct": -0.38 },
    "latency": { "p50": 3200, "p95": 8100, "delta_pct": -0.22 },
    "turns":   { "mu": 4.1, "delta_pct": -0.27 }
  }
}
```

### 6.2 `GET /loops/{id}/lineage` (EXTEND)

Each row gains `metrics: { atoms, delta_vs_prev: {atom: pct} }` for inline strip rendering.

### 6.3 `GET /bakeoffs/{id}/results` (EXTEND)

Each row includes `tokens_used`, `cap_hit_pct`, `model_cost_usd`, `score_per_1k_tok`, plus `score_ci_low`/`high` if N ≥ 5.

### 6.4 `POST /bakeoffs` (EXTEND)

Accepts `budget_per_item_tokens: int = 2048`.

## 7 · Frontend

### 7.1 `<MetricsBanner loopId>` (NEW)

5-atom row, fixed at top of `/loops/[id]`. Uses `cognition.css` tokens. Pulse on atom value when it changes (live-update). Δ% shown green if positive direction, muted if regression. CI shown as `±x` after μ; "N=20" subtitle.

### 7.2 `<LineageRow>` extension

Right-aligned 5-cell strip per lineage row. `font-variant-numeric: tabular-nums` for column alignment. Δ vs previous row shown after each value, color-coded.

### 7.3 `<BakeoffResultsTable>` (REPLACE existing)

Paper-style table. Columns: model · score (μ ± CI) · tokens used · cap-hit % · cost · latency p50 · score/1k tok. Sortable by any column. ★ on top-scoring row. Cap-hit ≥ 10% renders in warning color.

## 8 · Testing

Mock-first (TDD London) per CLAUDE.md.

- **Unit:** `aggregate_lineage_metrics` — bootstrap CI determinism (seed RNG), σ correctness, p50/p95 with edge N=1, empty traces handling.
- **Unit:** reasoning-token extraction — fixtures for Anthropic / OpenAI o1 / Gemini 2.5 response shapes; verify each path returns correct count.
- **Integration:** end-to-end loop with mock LLM client → assert L0 baseline node persisted before L1; assert all atoms populated on lineage_nodes.
- **Integration:** bakeoff with stub executor → assert `tokens_used`, `cap_hit_pct`, `score_per_1k_tok` populated; assert ★ winner picks highest-score row.
- **Frontend:** banner renders `±` and `Δ%` correctly with edge cases (N=1 → no CI; baseline absent → "—" rather than `Δ NaN%`).

## 9 · Out of scope (explicit)

- Paired bootstrap on Δ + p-values per atom (rigor level 3 from brainstorming) — defer; level 2 (CI on score only) ships now.
- Cost-cap and time-cap bakeoff modes — defer; token-cap matches existing single-shot architecture and is the only one shipping.
- Pareto scatter chart in bakeoff — table only ships now; scatter is a follow-up.
- Naive-optimizer baseline (option B from baseline brainstorming) — defer; original-agent baseline ships only.
- Win-rate vs baseline atom (Arena-style) — defer.
- Sparkline trend panel above lineage — defer; inline strip ships only.

## 10 · Acceptance — judge-facing pitch

After this ships, a judge demo can include this exact statement, with every number traceable:

> "Gamma improved this dropped-in agent's rubric score from 0.550 to 0.696 (Δ +0.146 ± 0.04 95% CI, N=20 bootstrap) while reducing tokens 41%, cost 38%, latency 22%, and turns 27%. In a 5k-token-cap controlled bakeoff across four frontier models on the same eval items, sonnet-4-6 wins on score-per-1k-tok at 0.187 with zero cap-hit pressure."

Every atom, every Δ, every CI is auto-generated from persisted `lineage_nodes` and `bakeoff_results` columns. Nothing is invented. Every claim is one click from its provenance.
