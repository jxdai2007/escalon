# escalon — Design Document

**Project:** escalon — architecture-aware meta-optimizer for LLM agents
**Status:** APPROVED (post-exploration, post-2026-SOTA-pivot, post-deep-read-of-10-papers)
**Event:** LA Hacks 2026
**Team:** 2 people
**Budget:** ~60 hours elapsed (~50 effective, sleep baked in)
**Generated:** 2026-04-23 via `/office-hours` after multi-session exploration
**Supersedes:** `/Users/jollenshoulddai/.gstack/projects/Hackathons/jollenshoulddai-master-design-20260423-160826.md` (marked EXPLORATORY)

---

## 1. Problem Statement

AI agents and multi-agent systems fail in architecture-specific ways. A solo humor captioner fails from "no critique loop." A 3-agent coding team fails from "one block carries 70% of the blame." A ReAct RAG agent fails from "retrieval noise flooding context." Today's auto-optimization tools (DSPy, TextGrad, OPRO, PromptBreeder, MCE, JudgeFlow) each apply a **fixed** method regardless of agent shape. There is no system that inspects an agent's architecture + failure mode and picks the right optimization *method*.

Escalon is that meta-layer.

**Sales pitch (the user's words, preserved):** *"you give us an agent, we tell you how to measure its success and improve it."*

## 2. Research Claim / Novelty

**Claim:** Given `(agent, task)` → predict which optimization-method class (prompt-rewrite vs. topology-edit vs. critic-insert vs. context-compress vs. block-targeted iteration vs. …) is most likely to produce the largest improvement under a task-appropriate rubric.

**Precedent / gap (as of April 2026):**

- **DSPy / MIPRO** always applies bootstrap few-shot + instruction search. No architecture inspection.
- **TextGrad** backpropagates text gradients through a user-defined graph. User picks what to optimize.
- **OPRO / PromptBreeder / EvoPrompt** all evolve prompt text via fixed evolutionary or meta-prompt procedures.
- **MCE (2601.21557)** co-evolves context-engineering *skills* + artifacts. Fixed within its own paradigm.
- **JudgeFlow (2601.07477)** scores block-level blame then applies a single optimizer (Add / Modify / Remove block). Architecture-agnostic dispatch.
- **CASTER (2601.19793)** routes across *model scales* (big model vs. small model) based on graph topology. Closest to our claim but at the wrong level of abstraction — it picks *which LLM*, not *which optimization method*.

Nobody has shipped architecture-aware *method* selection across optimizer families. That's escalon's contribution.

## 3. Building Blocks Reused (2026 SOTA)

Escalon does not reinvent the eval stack. It composes the following:

| Paper | Used as | Port cost | Notes (from deep-read) |
|---|---|---|---|
| [AdaRubric (2603.21362)](https://arxiv.org/abs/2603.21362) | Rubric generator | 2 hr | Vendor the repo (no pip). 3-stage pipeline: generate → eval → DimensionAwareFilter. Params: N=5, λ=0.5, θ_j=2.5 |
| PoLL-style panel (not JAF) | Judge panel | 1 hr | JAF deep-read: JAF is single-judge-with-neighborhoods, cohort-specific. We use PoLL (3 diverse judges + position-swap) instead. Cite JAF as related |
| [ArenaRL (2601.06487)](https://arxiv.org/abs/2601.06487) | Tournament ranking | 2 hr | **Seeded Single-Elimination**, not Swiss. 2(N−1) judge calls. Rank-based quantile rewards (no Bradley-Terry in hot path) |
| [JudgeFlow (2601.07477)](https://arxiv.org/abs/2601.07477) | Block-level blame | 2 hr | Judge prompt + rank permutation aggregation (≥3 failures required) |
| [Architecture-Aware (2601.19583)](https://arxiv.org/abs/2601.19583) | Component taxonomy inspiration | 2 hr (was 1) | 3-page proposal paper, no finished taxonomy. DIY taxonomy from the paper's framework + cited works (Mohammadi KDD '25, Lu AgentArcEval) |
| [CASTER (2601.19793)](https://arxiv.org/abs/2601.19793) | Related work / differentiation | 0 hr (not ported) | Binary Strong/Weak model router. Dual-branch (sem + meta). Does NOT select across optimization methods — that's escalon's wedge |

## 4. Architecture

```
 INPUT: (agent_code | agent_spec, task_description, example_inputs)
    │
    ├── [1] INTROSPECT
    │       classify archetype: solo | multi-agent | tool-heavy | rag-heavy | hybrid
    │       extract profile: { #blocks, #tools, max_context_len, uses_memory, uses_retrieval }
    │
    ├── [2] RUBRIC (AdaRubric)
    │       task_description → criteria list (3-6 dimensions) + scoring prompts
    │
    ├── [3] BASELINE
    │       run agent on N=20 example batch → collect traces + outputs
    │
    ├── [4] SCORE (JAF + ArenaRL)
    │       JAF: 3 diverse judges score each output per criterion (majority + position-swap)
    │       ArenaRL: pairwise tournament → Bradley-Terry ranking across outputs
    │       produces: per-output scalar score, per-criterion scores, variance
    │
    ├── [5] DIAGNOSE
    │       Architecture-Aware: component → failure-mode mapping
    │       JudgeFlow: per-trace block rank permutation, aggregated → blame vector
    │       output: { failure_modes: [...], block_blame: [{id, share}], root_cause_hypothesis }
    │
    ├── [6] ★ META-SELECT (the contribution)
    │       INPUT:  arch_profile + diagnosis + rubric criteria + strategy library
    │       LLM (Opus) picks 2-3 strategies + rationale for each
    │       OUTPUT: [{strategy, target_block, expected_gain, why}]
    │
    ├── [7] EXECUTE
    │       run each picked strategy in parallel, producing variant agents
    │       re-run each variant on the eval batch, re-score under same rubric
    │
    ├── [8] COMPARE
    │       pick winner by rubric-score delta vs. baseline
    │       if all worse → return "no improvement found" (honest failure)
    │
    └── [9] RETURN
            (baseline_score, winner, per_strategy_results, improved_agent_code, trace_log)
```

## 5. Component Specifications

### 5.1 Introspector (`src/escalon/introspect/`)

**Input:** agent code + trace from one sample run.

**Output:**
```python
class ArchProfile(BaseModel):
    archetype: Literal["solo", "multi-agent", "tool-heavy", "rag-heavy", "hybrid"]
    num_blocks: int
    num_tools: int
    max_context_len: int
    uses_memory: bool
    uses_retrieval: bool
    avg_tokens_per_run: int
    avg_turns: int
```

**Method:** zero-shot LLM classifier prompt + regex / AST extraction over source code. If code is provided, inspect it; if only a trace is available, classify from the trace pattern.

**Classifier prompt sketch (Appendix A).**

### 5.2 Rubric Layer (`src/escalon/eval/rubric.py`)

**Integration:** **vendor** AdaRubric (no pip package) from github.com/alphadl/AdaRubrics. Not pip-installable per deep-read of the paper.

**Three-stage pipeline (AdaRubric Algorithm 1):**

**Stage 1 — rubric generation.** ONE LLM call per task-description family, cached aggressively (reduces API cost >95%). Output schema per criterion: `dimension_name`, `weight` (w_j > 0, Σ w_j = 1.0), `criteria` array of 5 verbalized levels (γ¹=broken, γ³=acceptable, γ⁵=exemplary). Validation checks (cosine dist > 0.3 between dim names; weights sum to 1 ± 1%; all 5 levels populated); one retry on failure, else fall back to hand-written rubric (Appendix D).

**Stage 2 — per-step confidence-weighted eval.** For a trajectory with K steps × N dimensions, make K×N LLM calls producing `(score s_k,j ∈ {1..5}, confidence c_k,j ∈ [0,1], rationale)` per step/dim. Aggregate per-dimension via **Weighted Mean (WM, default)** with recency decay:
```
s̃_j = Σ_k (s_k,j · c_k,j · w_k) / Σ_k w_k   where w_k = exp(λ·k / max(K−1, 1)), λ=0.5
```
Final trajectory score S(τ) = Σ_j w_j · s̃_j.

**Stage 3 — DimensionAwareFilter.** Per-dimension minimum threshold (NOT global). Only trajectories with `all(s̃_j ≥ θ_j for j)` pass. Default θ_j = 2.5. Provably prevents masking (Proposition J.2 in paper) — global thresholds can let one dim drop to ~0 while still passing.

**Python interface we'll build against:**
```python
from adarubric import AdaRubric

rubric = AdaRubric(model="claude-sonnet-4-6", N=5, lambda_=0.5, delta_min=0.5, theta_j=2.5)
R = rubric.generate(task_description)                    # Stage 1, cached
scores = rubric.evaluate(trajectory, R)                  # Stage 2, K*N LLM calls
pairs  = rubric.filter_and_pair(trajs, scores, strategy="DimAware")  # Stage 3
```

**Hyperparameters (from paper ablations):** N=5 optimal (N=1 → r=0.61, N>6 diminishing); λ=0.5 optimal; θ_j=2.5 retains ~62% of pairs, best downstream SR. Changing to Haiku instead of GPT-4o drops r by ~0.11 — judge model quality matters.

**Cost reality:** K=8, N=5 → 40 LLM calls per trajectory evaluation. For an eval batch of 20, that's 800 calls per rubric run. Offset: Stage 1 cached across trajectories.

**Fallback:** if AdaRubric integration breaks or API cost blows up, hand-written rubrics per reference agent (Appendix D). The rubric layer is plumbing, not contribution — a hand-written rubric is acceptable.

### 5.3 Judge Panel — PoLL + MT-Bench hybrid (`src/escalon/eval/judge_panel.py`)

**Lineage:** PoLL (Verga et al. 2024, arXiv 2404.18796) gives us composition-as-debiasing — 3 diverse-family judges beat single GPT-4 at 7-8× lower cost, Cohen's κ boost of +0.15 on QA benchmarks. MT-Bench (Zheng et al. 2023, arXiv 2306.05685) gives us position-swap: without it, even GPT-4 flips on 40%+ of borderline preferences. PoLL by itself does NOT include position-swap; we layer it on. JAF is cited as related work only — deep-read confirmed it's not a panel in our sense (single-judge-with-neighborhoods, cohort-specific to cloud misconfig).

**Panel (3 judges, 3 different families via OpenRouter + direct Gemini):**

| Judge | Source | Purpose |
|---|---|---|
| `anthropic/claude-sonnet-4-5` | OpenRouter | Strong judge, Anthropic family |
| `google/gemini-2.5-flash` | Direct Gemini API (hackathon key) | Google family |
| `deepseek/deepseek-chat` OR `openai/gpt-4.1-mini` | OpenRouter | Third disjoint family |

All routed through an OpenAI-compatible client interface — one wrapper class, swap `base_url` + `model`.

**MT-Bench position-swap (copied verbatim from paper §4.2):**
```python
def judge_pairwise(a, b, criterion, judges):
    votes, swap_flips = [], 0
    for judge in judges:
        v_ab = judge.compare(a, b, criterion)       # A then B
        v_ba = judge.compare(b, a, criterion)       # swapped
        if v_ab == v_ba:
            swap_flips += 1                           # position-consistent (no bias)
            votes.append(v_ab)
        # else: judge flipped on swap → position bias → discard this vote
    if len(votes) >= 2:
        return {"verdict": majority(votes), "confidence": len(votes) / 3}
    return {"verdict": "tie", "confidence": 0.0, "swap_bias_rate": (3 - swap_flips) / 3}
```

Note: MT-Bench declares tie when vote flips on swap; we do the opposite — we keep votes that ARE consistent (swap didn't flip the verdict) and discard votes that flipped. Same effect, cleaner code.

**Aggregation rules (from PoLL §3.2):**
- Binary (pass/fail, "A wins") → majority vote across surviving judges
- Scalar (1-5 rubric score) → mean of surviving judges
- Ties → `{"verdict": "tie"}`, logged for reliability tracking

**Cost budget (for a full tournament run, N=20 outputs):**
- 2(N-1) = 38 pairwise comparisons (Seeded Single-Elim, see §5.4)
- × 3 judges × 2 orderings = 228 calls
- Via OpenRouter at ~$0.001/call avg (Sonnet ~$0.003, Gemini Flash ~$0.0002, Deepseek ~$0.0005) → **~$0.25 per tournament**
- AdaRubric adds ~800 calls per baseline eval → **~$0.80 per baseline run**
- Total per full pipeline run: **~$3-5**. Dev budget ~$50-100.

**Published reliability:** PoLL Cohen's κ = 0.749 (Haiku), 0.627 (GPT-4) on KILT/NQ. GPT-4 pairwise agreement with humans = 80-82% on MT-Bench controlled; 58% on creative/subjective. Our hybrid should land in the middle ~70%.

**Per-criterion pairwise scoring with position-swap:**
```python
def judge_pairwise(output_a, output_b, criterion, judges) -> dict:
    votes = []
    swap_inconsistencies = 0
    for judge in judges:
        v1 = judge.compare(a=output_a, b=output_b, criterion=criterion)
        v2 = judge.compare(a=output_b, b=output_a, criterion=criterion)  # swap
        if v1 == v2:
            swap_inconsistencies += 1    # position bias detected → discard this judge
            continue
        votes.append(v1)                  # v1 is the consistent call
    if len(votes) >= 2:
        return {"verdict": majority(votes), "confidence": len(votes) / 3}
    return {"verdict": "tie", "confidence": 0.0, "swap_bias_rate": swap_inconsistencies / 3}
```

**Failure handling:**
- If <2 judges agree after position-swap filter → declare tie, log for reliability tracking.
- If all 3 judges flip on position-swap → mark the pair as position-ambiguous, skip.

**Published reliability (from PoLL paper, Verga et al. 2024):** panel of 3 smaller models outperforms single GPT-4 across 3 judge settings and 6 datasets at 7× lower cost.

**Cost budget:** 3 judges × 2 orderings × N pairwise comparisons. For a tournament with 38 pairs (Seeded Single-Elim on N=20): 228 judge calls. At ~$0.001 per Haiku/flash/mini call → ~$0.20 per tournament run. Very cheap.

### 5.4 Tournament Ranking — ArenaRL port (`src/escalon/eval/tournament.py`)

**Method correction (from deep-read):** ArenaRL uses **Seeded Single-Elimination (O(N), 2(N-1) calls)**, NOT Adaptive Swiss. Also does not use Bradley-Terry MLE — uses rank-based quantile rewards + standardized advantages. Earlier spec was wrong. Port is simpler than I'd budgeted.

**Two phases (Table 2 of paper):**

**Phase 1 — Anchor-based seeding (N−1 comparisons):** Deterministic anchor = greedy-decoded output (or simply the first output as a stub). Judge each of the N−1 others against the anchor. Sort by relative score.

**Phase 2 — Single-elimination bracket (N−1 comparisons):** Seeded so seed 1 vs. seed N, seed 2 vs. seed (N−1), etc. Winner advances. Ranking = depth of survival, ties broken by accumulated seeding score.

Total: **2(N−1) = 38 judge calls for N=20.** Much cheaper than Swiss.

**Judge call is bidirectional** (position-swap baked in — already handled by panel layer):
```
(s_i, s_j) = J(x, τ_i, τ_j, u) + J(x, τ_j, τ_i, u)
```

**Output conversion (ArenaRL Eq. 6, 7):**
```python
rank = np.argsort(tournament_depths)[::-1]       # 0 = best
r_i = 1 - rank_i / (N - 1)                       # quantile reward in [0, 1]
A_i = (r_i - r_i.mean()) / (r_i.std() + 1e-8)    # standardized advantage
```

No confidence intervals. If we want BT scores (for cross-batch comparability), fit post-hoc via scipy on the win matrix:

```python
from scipy.optimize import minimize

def fit_bt(W: np.ndarray) -> np.ndarray:
    """Fit Bradley-Terry log-strengths. W[i,j] = wins of i over j."""
    n = W.shape[0]
    def neg_ll(theta):
        ll = 0.0
        for i in range(n):
            for j in range(n):
                if W[i, j] > 0:
                    ll += W[i, j] * (theta[i] - np.logaddexp(theta[i], theta[j]))
        return -ll
    return minimize(neg_ll, np.zeros(n), method="L-BFGS-B").x
```

**Full tournament pseudocode:**

```python
def run_tournament(query, outputs, rubric, judge_panel):
    anchor = outputs[0]
    # Phase 1: seeding
    scored = []
    for out in outputs[1:]:
        sa, so = judge_panel.pairwise(query, anchor, out, rubric)
        scored.append((out, so - sa))
    seeded = [outputs[0]] + [o for o, _ in sorted(scored, key=lambda x: -x[1])]
    # Phase 2: single-elimination
    survivors = list(seeded)
    depths = {id(o): 0 for o in seeded}
    while len(survivors) > 1:
        next_round = []
        for i in range(0, len(survivors) - 1, 2):
            a, b = survivors[i], survivors[i + 1]
            sa, sb = judge_panel.pairwise(query, a, b, rubric)
            winner = a if sa >= sb else b
            depths[id(winner)] += 1
            next_round.append(winner)
        if len(survivors) % 2 == 1:
            next_round.append(survivors[-1])
        survivors = next_round
    ranked = sorted(seeded, key=lambda o: depths[id(o)], reverse=True)
    n = len(ranked)
    rewards = [1 - r / (n - 1) for r in range(n)]
    advantages = [(r - np.mean(rewards)) / (np.std(rewards) + 1e-8) for r in rewards]
    return ranked, rewards, advantages
```

**Published numbers:** ArenaRL 41.8% avg win rate on Open-Travel vs GRPO 16.4% (~2.5× uplift at O(N) cost). Seeded Single-Elim matches Round-Robin gold standard (32.5% vs 32.9%) at 5× fewer calls.

**Port cost:** Revised down — ~2 hours (not 3). No BT fit needed in hot path; scipy BT is optional post-hoc.

### 5.5 Diagnosis (`src/escalon/eval/diagnose.py`)

**Major upgrade (from deep-read of Stalled/Biased/Confused paper + its replication package):** we now use the 16-mode (actually 17 with their RF-00 extension) failure-mode taxonomy from Riddell et al. (arXiv 2601.22208). Inter-rater Cohen's κ = 0.92. Replication package at `vendor/sbc-replication/` contains the verbatim judge prompt + 3,076 labeled agent traces we can mine for exemplars.

Two layers stacked:

**Layer A — Failure-mode classifier (SBC-grounded, top-8 subset for demo scope).**

The full paper taxonomy: 17 modes in 3 categories (General 7, RCA-specific 4, Procedural 5, +RF-00 structured-output-divergence added in repo). For our hackathon scope we adopt the **top 8** by prevalence × correctness-predictive-power:

| ID | Mode | Category | Scope | Why top-8 |
|---|---|---|---|---|
| RF-01 | Fabricated evidence | General | per-hypothesis | High prevalence on RAG (Agent 3), common on solo-LLM (Agent 1) |
| RF-04 | Temporal misordering | General | per-hypothesis | Multi-step agent common failure |
| RF-05 | Spurious causal attribution | General | per-hypothesis | Multi-agent + RAG |
| RF-08 | Evidential insufficiency | General | per-hypothesis | Universal across our 3 agents |
| RF-09 | Failure to update belief | Procedural | full-trace | Multi-agent (Agent 2), RAG (Agent 3) |
| RF-12 | Repetition / stalling | Procedural | full-trace | Loop-prone agents (Agent 3 ReAct) |
| RF-13 | Anchoring bias | General | per-hypothesis | Strongest negative predictor of correctness per paper |
| RF-15 | Internal contradiction | General | per-hypothesis | Multi-agent state, multi-block coders |

Cut for scope: RF-02, 03, 06, 07 (RCA-specific, need knowledge graph), RF-10 (simulation/role confusion, workflow-dependent sign flip), RF-11 (excessive speculation, overlaps with RF-12), RF-14 (invalid inference pattern, fuzzy), RF-16 (arithmetic error, rare).

**Classifier implementation:** copy the judge prompt from `vendor/sbc-replication/code/config/prompts/effect-to-cause/llm-judge-prompts.yaml` (lines 6-293), trim the taxonomy to our 8 modes, remove RCA-specific framing. Zero-shot — the paper's own prompt is zero-shot and achieves κ=0.92 without few-shot.

Two probe types (paper distinguishes scope):
- **Per-hypothesis probe** — RF-01, 04, 05, 08, 13, 15 — evaluated against each candidate answer
- **Full-trace probe** — RF-09, 12 — evaluated across the whole inference trajectory

**Optional exemplar boost:** `scripts/extract_sbc_exemplars.py` mines the 3,076 labeled traces in `vendor/sbc-replication/results/v4/evaluation/llm-judge/openai_batch_output_*.jsonl` to produce 2 exemplars per mode as few-shot anchors. Cost: 1 hour. Skip if budget tight.

**Component mapping** (adapted from paper; paper doesn't explicitly map modes to components):

| Mode | Primary component |
|---|---|
| RF-01 Fabricated evidence | memory / retrieval |
| RF-04 Temporal misordering | planner |
| RF-05 Spurious causal attribution | planner |
| RF-08 Evidential insufficiency | reflection / critique |
| RF-09 Failure to update belief | reflection / belief update |
| RF-12 Repetition/stalling | planner / loop controller |
| RF-13 Anchoring bias | planner / hypothesis generator |
| RF-15 Internal contradiction | reflection / consistency checker |

**Layer B — JudgeFlow block-blame (multi-block agents only):**

```python
def judgeflow_blame(failed_runs: list[Trace]) -> list[BlockBlame]:
    # For each failed run (rubric_score < epsilon), Judge LLM produces rank permutation
    # of blocks from most responsible (rank 1) to least responsible (rank M).
    # Aggregate: B_sel = argmin over blocks of Σ_t rank_k^(t)
    # Requires ≥ 3 failures for stable signal.
    # Epsilon auto-calibrated to 40th-percentile of baseline scores (ensures enough failures).
```

Judge prompt: Appendix B.

**Degenerate case (M=1):** Agent 1 (solo humor captioner) has a single block. JudgeFlow layer returns `insufficient_signal`. Diagnosis relies on Layer A only.

**Compound failures** (paper shows 68-80% co-occurrence rate): if multiple modes fire with high confidence, flag as compound; meta-selector picks 1 strategy per affected component, parallel execution handles the rest.

**Layer B — JudgeFlow block-blame (for multi-block agents):**
```python
def judgeflow_blame(failed_runs: list[Trace]) -> list[BlockBlame]:
    # for each failed run (rubric_score < 0.6), Judge LLM produces rank permutation
    # aggregate: B_sel = argmin over blocks of sum of ranks
    # need >= 3 failures for stable signal
    # if <3, return "insufficient signal" flag
```

Judge prompt: Appendix B.

### 5.6 ★ Meta-Selector (`src/escalon/introspect/selector.py`) — THE CORE

**Input:** `(arch_profile, diagnosis, rubric, strategy_library)`.

**Output:**
```python
class StrategyPick(BaseModel):
    strategy: str                    # e.g., "critic-insert"
    target: str                      # which block / component to apply to
    expected_gain: float             # predicted delta on primary rubric score
    rationale: str                   # 2-3 sentences
    expected_cost: int               # rough LLM-call count
```

**Algorithm:** single LLM call to Claude Opus with the strategy library as a structured prompt, the arch profile + diagnosis + rubric criteria as context. Opus returns a ranked list of up to 3 picks. Structured output via Anthropic's tool-use API for robustness.

**Prompt design (Appendix A, full text):** the key move is presenting the strategy library as a *catalog* — each entry has "when it helps" symptoms. Opus matches diagnosis symptoms to catalog entries.

**Fallback if meta-selector produces garbage:** rule-based default picks per archetype (hard-coded sensible defaults for each of the 3 reference agents' expected failure modes).

### 5.7 Strategy Library (`src/escalon/strategies/`)

Each strategy is a module with a uniform interface:
```python
async def apply(agent: AgentSpec, target: str, failure_examples: list[Trace]) -> AgentSpec:
    """Return a modified agent spec."""
```

**Consolidation from deep-reads:** `block-optimize` merged into `prompt-rewrite` (block-optimize IS iterative prompt-rewrite — the orchestrator loops). Saves 2 hrs.

**v0 (must ship — 5 strategies):**

1. **prompt-rewrite** (`strategies/prompt_rewrite.py`) — LLM rewrites target block's system prompt conditioned on failure examples. Orchestrator can invoke in iterative mode (block-optimize behavior: run, score, rewrite, repeat until no improvement for 2 iters).
2. **critic-insert** (`strategies/critic_insert.py`) — inserts a critic node downstream of `target`. Critic reads target's output and flags issues before propagation. **Universal safety — always OK to pick.**
3. **self-consistency** (`strategies/self_consistency.py`) — wraps target with N=3 sampling + aggregation. Only useful when task has verifiable signal (hardcoded rule enforced).
4. **self-refine** (`strategies/self_refine.py`) — reflect → revise loop (Madaan et al. 2303.17651). Max 4 iters (2-3 optimal). **HARDCODED FORBIDDEN on math/reasoning tasks** — paper shows 0% gain, 94% false-positive "everything looks good" feedback.
5. **context-compress** (`strategies/context_compress.py`) — RECOMP-style abstractive summarization before target block. Uses NO_CONTEXT sentinel + cosine-relevance pre-check. **HARDCODED FORBIDDEN on multi-hop tasks** — paper shows faithfulness drops 80→67% on HotpotQA.

**v1 (stretch — cut first if behind):**
6. `retrieval-reformulate` — rewrites retrieval queries on failure
7. `topology-trim` — removes redundant agent if critic finds no added value
8. `debate` — converts single-agent step into 2-agent debate (Du et al. 2305.14325)
9. `model-role-swap` — reassigns which model plays which role (MoA-lite)
10. `tool-restrict` — removes tools causing failures
11. `mce-context-evolve` — iterative context artifact rewrite

**Hardcoded rule module** (`src/escalon/introspect/rules.py`):

```python
FORBIDDEN = {
    # (strategy, task_property) -> reason to forbid
    ("self-refine", "math_reasoning"): "paper 2303.17651: 0% gain on math; 94% false-positive feedback",
    ("self-refine", "verifiable_correctness"): "math-adjacent; feedback LLM misses errors",
    ("context-compress", "multi_hop_reasoning"): "RECOMP 2310.04408: faithfulness drops 80→67%",
    ("self-consistency", "no_verifiable_signal"): "needs ground-truth-ish signal to aggregate",
}

ALWAYS_OK = {"prompt-rewrite", "critic-insert"}  # safe across all our reference agents

def validate_pick(strategy: str, task_properties: set[str]) -> tuple[bool, str]:
    """Return (allowed, reason). False blocks the meta-selector from picking this strategy."""
    for (forbidden_strategy, property_tag), reason in FORBIDDEN.items():
        if strategy == forbidden_strategy and property_tag in task_properties:
            return False, reason
    return True, "ok"
```

Pseudocode for each v0 strategy: Appendix C.

### 5.8 Execution Orchestrator (`src/escalon/orchestrator/`)

**Role:** run 2–3 picked strategies in parallel, re-evaluate each variant under the same rubric, pick winner.

```python
async def run_strategies(agent, picks: list[StrategyPick], eval_batch) -> OptimizationResult:
    async with asyncio.TaskGroup() as tg:
        variants = [tg.create_task(apply_and_eval(agent, pick, eval_batch)) for pick in picks]
    results = [v.result() for v in variants]
    winner = max(results, key=lambda r: r.mean_rubric_score)
    if winner.mean_rubric_score < agent.baseline_score:
        return OptimizationResult(status="no_improvement", all=results, winner=None)
    return OptimizationResult(status="improved", all=results, winner=winner)
```

**SSE stream:** emits events `strategy_start`, `strategy_progress`, `strategy_done`, `winner`, `no_improvement`.

## 6. API Contract

Six endpoints. Full JSON schemas below. Fastapi routes in `src/escalon/api/routes.py`.

### POST /api/agents — register an agent

```json
REQUEST:
{
  "code": "string (full agent source) | null",
  "spec": { "blocks": [...], "tools": [...] } | null,
  "task_description": "string",
  "example_inputs": ["string", ...]
}
RESPONSE:
{
  "agent_id": "uuid",
  "archetype": "solo" | "multi-agent" | "tool-heavy" | "rag-heavy" | "hybrid",
  "arch_profile": { "num_blocks": int, "num_tools": int, "max_context_len": int, ... }
}
```

### POST /api/agents/{id}/baseline — run baseline

```json
REQUEST: { "num_samples": 20 }
RESPONSE:
{
  "rubric": {
    "criteria": [ { "name": "str", "description": "str", "weight": 1.0 }, ... ]
  },
  "baseline_score": 0.47,
  "per_criterion": { "factual_accuracy": 0.51, ... },
  "samples": [ { "input": "...", "output": "...", "score": 0.5, "trace": [...] }, ... ]
}
```

### POST /api/agents/{id}/diagnose — run diagnosis

```json
REQUEST: {}
RESPONSE:
{
  "failure_modes": [
    { "component": "planner", "symptom": "overly verbose plans", "severity": "medium", "evidence": [...] }
  ],
  "block_blame": [
    { "block_id": "coder", "rank_share": 0.68 },
    { "block_id": "planner", "rank_share": 0.21 },
    { "block_id": "tester", "rank_share": 0.11 }
  ],
  "root_cause": "coder block struggles with multi-step problems, planner provides too little structure"
}
```

### POST /api/agents/{id}/select-strategies — pick strategies

```json
REQUEST: {}
RESPONSE:
{
  "picks": [
    { "strategy": "block-optimize", "target": "coder", "expected_gain": 0.15, "rationale": "68% blame concentrated here; iterative rewrite is highest expected value" },
    { "strategy": "prompt-rewrite", "target": "planner", "expected_gain": 0.08, "rationale": "planner outputs are verbose; rewriting for conciseness may propagate improvements downstream" },
    { "strategy": "critic-insert", "target": "coder", "expected_gain": 0.06, "rationale": "second-opinion on coder output catches common failure modes" }
  ],
  "selector_reasoning": "multi-agent architecture with concentrated blame suggests targeted block-level fix first, supplemented by upstream and downstream mitigation"
}
```

### POST /api/agents/{id}/optimize — SSE stream

```
EVENTS:
  event: strategy_start     data: { "strategy": "block-optimize", "target": "coder" }
  event: strategy_progress  data: { "strategy": "block-optimize", "iter": 1, "score": 0.52 }
  event: strategy_done      data: { "strategy": "block-optimize", "score": 0.68 }
  event: winner             data: { "strategy": "block-optimize", "score_delta": 0.21 }
```

### GET /api/agents/{id}/result — final report

```json
{
  "baseline_score": 0.47,
  "winner": {
    "strategy": "block-optimize",
    "target": "coder",
    "final_score": 0.68,
    "delta": 0.21,
    "improved_agent_code": "string"
  },
  "all_runs": [ ... ],
  "trace_log_url": "/api/agents/{id}/trace.zip"
}
```

## 7. Reference Agents (demo targets)

Three archetypes. Each is a pre-built agent we use in the demo.

### 7.1 Agent 1 — Solo humor captioner

**Module:** `src/escalon/agents/humor_captioner.py`

**Input:** New Yorker cartoon image + captioning task.

**Baseline:**
```python
def baseline_humor_captioner(cartoon: Cartoon) -> str:
    prompt = f"Write a funny caption for this New Yorker cartoon.\nScene: {cartoon.description}"
    return anthropic.messages.create(
        model="claude-opus-4-7",
        max_tokens=100,
        messages=[{"role": "user", "content": prompt}],
    ).content[0].text
```

**Eval batch:** 20 cartoons sampled from `yguooo/newyorker_caption_ranking` on HuggingFace.

**Rubric (hand-written fallback; AdaRubric would regenerate):**
- `surprise` — does the punchline violate expectation in a non-obvious way?
- `coherence` — is the twist internally consistent?
- `novelty` — would a human say "I haven't heard this before"?
- `economy` — is the joke tight, no wasted words?

**Anchor:** Bradley-Terry rating vs. dataset's human preference pairs.

**Expected diagnosis:** single-block architecture, no critique loop, no multi-sample aggregation.

**Expected meta-selector picks:** `self-consistency` (N=3 samples + LLM-vote), `critic-insert` (critic scores each candidate), `prompt-rewrite` (Rubric-aware prompt).

**Expected delta:** +0.10 to +0.18 on rubric score.

### 7.2 Agent 2 — Multi-agent coder

**Module:** `src/escalon/agents/multi_agent_coder.py`

**Architecture:** 3 blocks in sequence.
- `planner` (Sonnet) — reads problem, outputs plan
- `coder` (Sonnet) — reads plan, writes code
- `tester` (Sonnet) — reviews code, requests revision if needed

**Input:** HumanEval problem.

**Eval batch:** 20 HumanEval problems (public, ~$1 of API cost).

**Rubric:**
- `correctness` — pass@1 on unit tests (0 or 1)
- `style` — AdaRubric on code readability + idiomaticity
- `efficiency` — tokens + turns normalized

**Anchor:** `correctness` is ground truth (unit tests). Style/efficiency: JAF panel.

**Expected diagnosis:** 60-70% blame on `coder` block; `planner` verbose; `tester` often redundant.

**Expected meta-selector picks:** `block-optimize` on `coder`, `prompt-rewrite` on `planner`, `context-compress` between blocks.

**Expected delta:** +0.15 to +0.25 on correctness + modest gains on efficiency.

### 7.3 Agent 3 — Tool-heavy ReAct RAG

**Module:** `src/escalon/agents/react_rag.py`

**Architecture:** ReAct loop with 2 tools — `search(query)` and `lookup(entity)`.

**Input:** HotpotQA multi-hop question.

**Eval batch:** 20 HotpotQA questions (public dataset).

**Rubric:**
- `exact_match` — ground truth answer match
- `reasoning_quality` — AdaRubric on the reasoning trace
- `efficiency` — number of tool calls

**Expected diagnosis:** retrieval noise, redundant tool calls, long concatenated context.

**Expected meta-selector picks:** `context-compress` on retrieved passages, `critic-insert` after each search step, `self-refine` on the final answer.

**Expected delta:** +0.10 to +0.20 on exact match, -20% to -40% tool calls.

## 8. Data Sources

| Dataset | Source | Size | License | Notes |
|---|---|---|---|---|
| New Yorker Cartoon Captions | HuggingFace `yguooo/newyorker_caption_ranking` | 250M+ ratings, 2.2M captions | CC-BY-NC-4.0 | Use 20 cartoons for eval batch |
| HumanEval | HuggingFace `openai_humaneval` | 164 problems | MIT | Use 20 problems |
| HotpotQA | HuggingFace `hotpot_qa` (distractor split) | 7405 dev examples | CC-BY-SA-4.0 | Use 20 questions |

Download script: `scripts/download_data.py` (writes to `data/` which is gitignored).

## 9. Storage Schema (SQLite)

```sql
CREATE TABLE agents (
    id TEXT PRIMARY KEY,
    archetype TEXT NOT NULL,
    arch_profile_json TEXT NOT NULL,
    task_description TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE runs (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL REFERENCES agents(id),
    phase TEXT NOT NULL,  -- baseline | variant
    strategy TEXT,        -- null for baseline
    rubric_score REAL,
    trace_json TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE diagnoses (
    agent_id TEXT PRIMARY KEY REFERENCES agents(id),
    failure_modes_json TEXT NOT NULL,
    block_blame_json TEXT NOT NULL,
    root_cause TEXT
);

CREATE TABLE strategies_picked (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT NOT NULL REFERENCES agents(id),
    strategy TEXT NOT NULL,
    target TEXT,
    expected_gain REAL,
    rationale TEXT
);
```

## 10. Demo Plan

Demo length: 2 minutes. Pre-recorded optimization videos + live result inspection.

**Beat sheet:**

- **0:00–0:10** — hook slide: "Every auto-optimizer today applies one fixed method. Escalon picks the right method for your agent's architecture." Show AlphaEvolve → escalon logo transition.
- **0:10–0:30** — show reference agent 1 (humor). Cartoon on screen. Baseline caption (meh). Show diagnosis: "single-block, no critique loop." Show picked strategies. *Cut to pre-recorded optimization, 5x speed, 15 sec of video.* Final improved caption appears.
- **0:30–0:50** — same for agent 2 (HumanEval coder). Show baseline fail → diagnosis "blame concentrated on coder, planner verbose" → strategies picked → *pre-recorded 15-sec optimization* → final pass@1 improvement shown.
- **0:50–1:10** — same for agent 3 (HotpotQA). Show baseline trace (many tool calls, wrong answer) → diagnosis "retrieval noise" → strategies → *pre-recorded* → improved answer + tool-call reduction chart.
- **1:10–1:30** — comparison slide: "Same platform. Three agents. Three different optimization strategies auto-picked. Three different improvements." Show a 2x3 grid: (before, after) × (agent 1, 2, 3).
- **1:30–1:45** — research claim slide: prior art table showing DSPy / TextGrad / OPRO / CASTER all apply fixed methods. Escalon is the meta-layer.
- **1:45–2:00** — live moment: drag in a fresh agent (planted but unseen by judges), show diagnosis + picks in real time (~30 sec), skip the optimization, just show the picks + rationale. Cleanly end on "the strategy selection is the product."

**Fallback if live moment breaks:** a 4th pre-recorded agent in reserve. Hot-swap without skipping a beat.

## 11. Time Budget — 60 hrs

| Phase | Hours | Deliverable |
|---|---|---|
| Setup | 0–5 | Repo, uv env, Anthropic/OpenRouter/Gemini keys in .env, **vendor AdaRubric + SBC-replication**, API endpoint stubs with fixtures, shared OpenAI-compatible client wrapper |
| Eval stack | 5–14 | PoLL+MT-Bench panel (2h), Seeded Single-Elim tournament (2h), AdaRubric wrapper with caching (2h), JudgeFlow block-blame (2h), SBC-grounded classifier (top-8 modes, port judge prompt) (2h) |
| Reference agents | 14–24 | Agent 1 humor (3h) + Agent 2 coder (4h) + Agent 3 ReAct (3h), with baselines captured |
| Strategy library v0 | 24–34 | 5 strategies × 2h (prompt-rewrite+iterative loop, critic-insert, self-consistency, self-refine, context-compress-with-gate) |
| Hardcoded rules module | 34–35 | FORBIDDEN table + `validate_pick()` + unit tests |
| Self-refine per-agent prompts | 35–38 | Feedback + refine prompts for Agent 1 + 3 (skip Agent 2 — math-forbidden) |
| Meta-selector + orchestrator | 38–46 | Introspector (2h) + selector prompt (2h) + parallel orchestrator (4h) |
| Integration end-to-end | 46–52 | Full pipeline runs on all 3 reference agents; epsilon calibration; compound-failure test |
| Record demos | 52–56 | Screen-record optimization runs, speed up 5x, edit |
| Polish + rehearsal + buffer | 56–60 | UI polish (teammate), rehearse, final slide tweaks |

**Checkpoints:**
- Hour 5: API contract locked, teammate unblocked.
- Hour 14: eval stack runs end-to-end on a dummy agent.
- Hour 24: all 3 reference agents have baselines recorded.
- Hour 36: all 6 v0 strategies individually runnable.
- Hour 44: meta-selector picks strategies end-to-end for one agent.
- Hour 50: full pipeline runs on all 3 agents.
- **If any checkpoint is missed by >2 hrs:** cut v1 strategies immediately, skip the live moment in the demo, simplify UI.

## 12. Risk Register

| Risk | P | Impact | Mitigation |
|---|---|---|---|
| AdaRubric integration breaks | Med | 4 hrs | Hand-written rubrics per agent (already drafted App. D) |
| Panel judges disagree on most pairs (position-swap kills most votes) | Med | 2 hrs | Widen tie handling; if still stuck, collapse to single stronger judge + explicit swap check |
| Seeded single-elim anchor is a bad choice (accidentally-ranked low) | Low | 1 hr | Ensemble anchor (use 2 anchors, avg the seeds) |
| Component classifier is noisy / non-deterministic | Med | 3 hrs | Few-shot the classifier with 5 hand-labeled trace examples per component; only trust confidence ≥ 0.7 |
| Meta-selector picks garbage | Med | Demo-killer | Hard-coded fallback picks per archetype (App. A) |
| Strategy implementation subtly broken | High | 2 hrs each | Unit tests on each strategy with a dummy agent |
| SSE streaming flaky in prod | Low | 1 hr | Fall back to polling every 2 sec |
| Anthropic API rate limits | Med | 2 hrs | Run eval batches overnight hours 20-23; stage API calls |
| Demo runs too slow to pre-record | Low | 1 hr | Record early, at hour 44 not hour 50 |
| Frontend not ready by demo | Med | Demo | Backend-only view via curl + tmux; not ideal but works |

## 13. What's Cut (explicitly not shipping)

- **Goodhart audit** (2602.15222) — deferred to v1.
- **`block-optimize` as separate strategy** — consolidated into `prompt-rewrite` with iterative orchestrator mode.
- **Full 16 SBC failure modes** — using top 8 (RF-01, 04, 05, 08, 09, 12, 13, 15). Cut: RCA-specific (02, 03, 06, 07), workflow-dependent (10), redundant (11), fuzzy (14), rare (16).
- **v1 strategies 6–11** — ship only if hour-46 checkpoint is ahead.
- **Trojan-horse floor montage** — teams not recruited. Drop from narrative.
- **Few-shot exemplar mining from SBC replication** — optional (1 hr); zero-shot SBC prompt achieves κ=0.92.
- **Auto-rubric for truly novel tasks outside known archetypes** — AdaRubric + hand-fallbacks cover our 3 demo tasks.
- **Coupled rubric + agent co-evolution** (C2 / Rubric-ARM) — not the novelty claim.
- **Multi-tenant / auth / persistent accounts** — local SQLite only.
- **CI/CD / deploy pipeline** — everything runs locally off one laptop.

## 14. Open Questions

1. **AdaRubric licensing** — confirm the GitHub repo license permits hackathon use. Skim before wiring.
2. **Demo video format** — mp4 with captions, or gif? Leaning mp4 for quality.
3. **"Live moment" agent** — planted 4th reference agent or actual spectator-suggested one? Safer: planted, scripted.
4. **Judge cost** — 3 judges × 20 outputs × multiple rubrics = ~1200 LLM calls per full pipeline run. With Haiku + gpt-4.1-mini + gemini-flash: ~$3-5 per full run. Manageable.
5. **What happens if Opus picks a strategy that has no clear target block?** (e.g., `self-consistency` on a solo agent where there's only one block.) Selector needs to handle this — default to "whole agent."

---

# Appendix A — Meta-Selector Prompt (draft)

```
You are escalon, a meta-optimizer for LLM agents. Your job: given a description of
an agent, its observed failure modes, its scoring rubric, and a library of
optimization strategies, pick the 2-3 strategies most likely to produce the
largest improvement.

AGENT PROFILE:
{arch_profile_json}

DIAGNOSIS:
Failure modes: {failure_modes}
Block-level blame (if multi-block): {block_blame}
Root cause hypothesis: {root_cause}

RUBRIC CRITERIA (what we're optimizing for):
{criteria_list}

STRATEGY LIBRARY:
[each entry has: name | when_it_helps_symptoms | target_granularity | expected_cost]

1. prompt-rewrite     | weak prompt, consistent missed criteria            | block | 20 LLM calls
2. critic-insert      | high error rate, no self-check, hallucinations     | block | 40 LLM calls
3. self-consistency   | inconsistent outputs across re-runs                | block | N * baseline cost
4. self-refine        | mediocre first drafts, improvement with iteration  | block | 3x baseline cost
5. context-compress   | long-context degradation, retrieved noise          | inter-block | 20 LLM calls
6. block-optimize     | one block carries most blame                       | block | 100 LLM calls

Return JSON:
{
  "picks": [
    {
      "strategy": "...",
      "target": "block_id or 'whole_agent'",
      "expected_gain": 0.0-1.0,
      "rationale": "2-3 sentences connecting diagnosis to strategy"
    }
  ],
  "selector_reasoning": "1-paragraph overview of why these picks over others"
}

Rules:
- At most 3 picks.
- Do not pick 2 strategies targeting the same block unless they compose (e.g., self-consistency + critic-insert).
- If no strategy clearly matches, return picks=[] with reasoning.
- Prefer cheaper strategies when expected gains are similar.
```

**Hardcoded fallback per archetype (if Opus returns garbage):**
```python
FALLBACK = {
    "solo":         ["self-consistency", "critic-insert", "prompt-rewrite"],
    "multi-agent":  ["block-optimize", "prompt-rewrite", "context-compress"],
    "tool-heavy":   ["context-compress", "critic-insert", "self-refine"],
    "rag-heavy":    ["context-compress", "critic-insert", "self-refine"],
}
```

---

# Appendix B — JudgeFlow Judge Prompt

```
You are judging an agent workflow that FAILED at its task.

TASK:
{task_description}

REFERENCE CRITERIA:
{rubric_criteria}

WORKFLOW BLOCKS (execution order):
{for each block: id, name, input_summary, output_summary}

FINAL OUTPUT:
{final_output}

RUBRIC SCORE: {score} (below threshold {epsilon}; this run failed)

Rank the blocks from most responsible for the failure (rank 1) to least responsible (rank {M}).

For each block, consider:
- Did its output contain the critical deviation?
- Counterfactually, if this block had been correct, would the final output have passed?
- Is this block the root cause or propagating an upstream mistake?

Each rank 1..M assigned to exactly one block (strict permutation).

Return JSON:
{
  "reasoning": "1-3 sentences",
  "ranks": [
    {"block_id": "...", "rank": 1, "why": "..."},
    ...
  ]
}
```

---

# Appendix C — Strategy Pseudocode

### prompt-rewrite

```python
async def apply(agent, target, failure_examples):
    # 1. Collect 3-5 failure traces showing target block's output
    # 2. Prompt LLM: "given this block's system prompt and these failure examples,
    #                rewrite the prompt to address the failure patterns"
    # 3. Return new agent spec with target's prompt replaced
    new_prompt = await llm_rewrite_prompt(
        original=agent.blocks[target].prompt,
        failures=failure_examples,
        rubric=agent.rubric
    )
    return agent.with_block(target, prompt=new_prompt)
```

### critic-insert

```python
async def apply(agent, target, failure_examples):
    # Create new critic block. Its prompt is conditioned on rubric criteria
    # and common failure patterns in failure_examples.
    critic_prompt = await generate_critic_prompt(
        target_block=agent.blocks[target],
        failures=failure_examples,
        rubric=agent.rubric,
    )
    critic_block = Block(
        id=f"critic_of_{target}",
        prompt=critic_prompt,
        model="claude-sonnet-4-6",
    )
    # Inserts critic between target and the next block. If target is terminal,
    # critic wraps final output with a revise-if-needed loop.
    return agent.insert_after(target, critic_block, behavior="revise_if_flagged")
```

### self-consistency

```python
async def apply(agent, target, failure_examples):
    # Wrap target block with N=3 sampling + aggregator.
    # For scalar/classification tasks: majority vote.
    # For generative tasks: LLM-aggregator prompted with rubric criteria.
    N = 3
    block = agent.blocks[target]
    new_block = SelfConsistencyWrapper(block, n_samples=N, aggregator=aggregator_for(agent.task_type))
    return agent.with_block(target, new_block)
```

### self-refine

```python
async def apply(agent, target, failure_examples):
    # Wrap target with reflect→revise→reflect loop. Stop when critic says no issues
    # or max_iters reached.
    block = agent.blocks[target]
    new_block = SelfRefineWrapper(block, max_iters=3, reflection_prompt=...)
    return agent.with_block(target, new_block)
```

### context-compress

```python
async def apply(agent, target, failure_examples):
    # Add a summarization step BEFORE the target block.
    # Summarizer reads the agent's current context at that point, outputs a
    # compressed version (~20% of original length).
    summarizer = Block(
        id=f"summarize_before_{target}",
        prompt="Summarize this context in ~20% of its length, preserving facts needed for: " + agent.task_description,
        model="claude-haiku-4-5",
    )
    return agent.insert_before(target, summarizer)
```

### block-optimize

```python
async def apply(agent, target, failure_examples):
    # JudgeFlow-style: iterate prompt-rewrite + re-eval on target block.
    # Keep if improves, else revert. Stop when 2 iterations produce no improvement.
    current = agent
    no_improvement_count = 0
    while no_improvement_count < 2:
        candidate = await prompt_rewrite.apply(current, target, get_latest_failures(current))
        if rubric_score(candidate) > rubric_score(current):
            current = candidate
            no_improvement_count = 0
        else:
            no_improvement_count += 1
    return current
```

---

# Appendix D — Rubric Criteria per Reference Agent (fallback if AdaRubric fails)

### Agent 1 — Humor captioner

```python
RUBRIC_HUMOR = [
    Criterion(
        name="surprise",
        description="Does the punchline violate an expectation in a non-obvious way? Score higher for unexpected turns, lower for predictable setups.",
        scale="0-1", weight=1.0,
    ),
    Criterion(
        name="coherence",
        description="Is the twist internally consistent with the setup? Score higher for surprises that still make sense in context, lower for non-sequiturs.",
        scale="0-1", weight=1.0,
    ),
    Criterion(
        name="novelty",
        description="Would a typical reader say 'I haven't heard this one before'? Score higher for fresh material, lower for stock jokes.",
        scale="0-1", weight=1.2,
    ),
    Criterion(
        name="economy",
        description="Is the joke tight? Does every word earn its place? Score higher for concise punchlines, lower for over-explained setups.",
        scale="0-1", weight=0.8,
    ),
]
```

### Agent 2 — Multi-agent coder

```python
RUBRIC_CODER = [
    Criterion(
        name="correctness",
        description="Pass@1 on unit tests. Binary 0 or 1 per problem.",
        scale="0-1", weight=3.0,  # dominant criterion
    ),
    Criterion(
        name="style",
        description="Is the code idiomatic Python? Good variable names? Appropriate abstractions? Score as if reviewing a colleague's PR.",
        scale="0-1", weight=1.0,
    ),
    Criterion(
        name="efficiency",
        description="Is the solution unnecessarily long or complex? Count of lines + time complexity.",
        scale="0-1", weight=0.5,
    ),
]
```

### Agent 3 — Tool-heavy ReAct RAG

```python
RUBRIC_RAG = [
    Criterion(
        name="exact_match",
        description="Does the final answer exactly match the ground truth (normalized)?",
        scale="0-1", weight=3.0,
    ),
    Criterion(
        name="reasoning_quality",
        description="Does the reasoning trace show clear multi-hop logic? Are intermediate facts used correctly?",
        scale="0-1", weight=1.0,
    ),
    Criterion(
        name="tool_efficiency",
        description="Number of tool calls relative to minimum needed. Penalize redundant searches.",
        scale="0-1", weight=0.5,
    ),
]
```

---

# Appendix F — Hardcoded Meta-Selector Rules (`src/escalon/introspect/rules.py`)

Paper-cited rules that override the meta-selector LLM's preferences. Each rule has a citation so the reasoning is auditable.

```python
# FORBIDDEN[(strategy, task_property)] = citation + reason
FORBIDDEN = {
    ("self-refine", "math_reasoning"):
        "Madaan et al. 2023 (arXiv 2303.17651): 0% improvement on math tasks; 94% of ChatGPT feedback was 'everything looks good' (false positive)",

    ("self-refine", "pure_verification"):
        "Same paper: self-refine depends on the feedback LLM detecting errors it couldn't detect on first generation; fails on verifiable-correctness tasks",

    ("context-compress", "multi_hop_reasoning"):
        "Xu et al. 2023 RECOMP (arXiv 2310.04408): abstractive compression on HotpotQA drops faithfulness from 80-97% to 67%; multi-doc synthesis across hops is unreliable",

    ("self-consistency", "no_verifiable_signal"):
        "Wang et al. 2022 (arXiv 2203.11171): self-consistency works via majority vote or LLM-aggregation; needs a verifiable-ish signal, else aggregating N bad samples gives a bad sample",

    ("debate", "single_block_agent"):
        "Du et al. 2023 (arXiv 2305.14325): debate requires multiple agents to argue; degenerate on solo-LLM architectures",

    ("topology-trim", "single_block_agent"):
        "Nothing to trim",
}

# ALWAYS_OK: strategies with no known contraindications for our 3 reference agents
ALWAYS_OK = {"prompt-rewrite", "critic-insert"}
```

Task-property tags inferred by the introspector:
- `math_reasoning` — task_description matches `{"calculate", "prove", "solve", "equation", ...}` OR HumanEval-style code+math
- `pure_verification` — HumanEval / unit-test-pass style
- `multi_hop_reasoning` — HotpotQA-style OR task_description matches `{"multi-hop", "multiple documents", "combine", ...}`
- `no_verifiable_signal` — creative / open-ended / subjective tasks (humor captioner)
- `single_block_agent` — arch_profile.num_blocks == 1

Meta-selector algorithm becomes:
```python
picks = opus.pick_strategies(arch, diagnosis, rubric, library)  # LLM picks
valid_picks = [p for p in picks if validate_pick(p.strategy, task_props)[0]]
if len(valid_picks) < len(picks):
    # Some picks were vetoed by rules; re-query LLM with the vetoes as context
    picks = opus.pick_strategies(arch, diagnosis, rubric, library, vetoes=vetoed_picks)
```

---

# Appendix G — SBC Failure-Mode × Reference-Agent Priority Matrix

Which of our top-8 modes are most likely to fire per agent, from the deep-read of arXiv 2601.22208:

| Mode | Agent 1 Humor | Agent 2 HumanEval | Agent 3 HotpotQA |
|---|---|---|---|
| RF-01 Fabricated evidence | **HIGH** (LLM invents context) | MED | **HIGH** (RAG misses → LLM fills in) |
| RF-04 Temporal misordering | LOW | MED | **HIGH** (event-ordering in retrieval) |
| RF-05 Spurious causal attribution | MED | **HIGH** | **HIGH** |
| RF-08 Evidential insufficiency | **HIGH** | MED | MED |
| RF-09 Failure to update belief | LOW | **HIGH** (multi-turn state) | **HIGH** |
| RF-12 Repetition/stalling | LOW | **HIGH** | **HIGH** (loop-prone ReAct) |
| RF-13 Anchoring bias | **HIGH** | **HIGH** | **HIGH** |
| RF-15 Internal contradiction | LOW | **HIGH** (multi-agent state) | MED |

**Priority modes per agent for the demo:**
- Agent 1 (Captioner): RF-01, RF-08, RF-13
- Agent 2 (Coder): RF-09, RF-12, RF-15 (+RF-13)
- Agent 3 (ReAct RAG): RF-01, RF-04, RF-09, RF-12 (+RF-13)

RF-13 (Anchoring) fires on all three — it's the universal failure mode of pretrained LLMs. Strongest negative predictor of correctness per the paper (RR < 0.55 → ≥45% correctness drop).

---

# Appendix E — CASTER Differentiation Paragraph (ready for paper Related Work)

From the deep-read of CASTER (Liu et al., arXiv:2601.19793v1, Jan 2026). Paste-able for the paper's Related Work section.

> CASTER (Liu et al., 2026) is the closest prior work to escalon in the multi-agent routing paradigm, introducing a Dual-Branch Feature Fusion router that combines semantic task embeddings with structural agent-role features to dynamically allocate sub-tasks to Strong or Weak model tiers, reducing inference costs by up to 72.4% while matching strong-model quality. However, CASTER's action space is strictly confined to model-scale selection within a fixed provider's model family — it has no mechanism for selecting across optimization method families such as DSPy, TextGrad, JudgeFlow, or MCE, and its structural features encode only agent role and context length rather than optimizer-relevant signals like failure mode taxonomy, gradient feedback availability, or annotation budget. Furthermore, CASTER treats task failure as a binary re-labeling signal without diagnosing the underlying failure mode, whereas escalon's meta-selector uses failure mode analysis as a primary routing signal to match tasks to the optimization paradigm best suited to correct the specific deficiency. escalon thus extends CASTER's routing principle from the model-scale axis to the optimization-method axis, introducing a richer feature space and a multi-class routing objective that CASTER's architecture does not support.

**Borrowable architecture patterns from CASTER (for the meta-selector):**
- Dual-branch fusion (semantic embedding + structural meta-features). We replace CASTER's 6-dim meta vector (4 role one-hot + 1 context len + 1 risk flag) with an optimizer-relevant meta vector (failure-mode one-hot, has-ground-truth flag, annotation budget tier, num blocks, uses-tools flag, avg tokens).
- Negative-feedback re-labeling for iterative training. If we pick strategy X and it underperforms, force-label that `(arch, failure_mode)` tuple as "not X." Cheaper than RL.
- Cold-start synthetic data via LLM-generated task instances across difficulty tiers. Useful when we don't have real (agent, strategy, outcome) data yet.

**Not-borrowable:**
- Binary sigmoid output head — escalon needs multi-class over N optimization strategies.
- Meta-feature design — CASTER's features are agent-role-specific, not optimizer-selection-specific.

---

# What I noticed about how you think (carried over)

- You caught JudgeFlow's coding/math-only limitation unprompted. Paper-reading-with-a-product-lens is rare this early.
- You found the trojan-horse demo hook on your own — "show improvements across teams on hackathon floor" — and later kept pulling back to the universal vision every time I tried to narrow. Trusting that instinct was correct.
- You demanded 2026 SOTA instead of accepting 2023–2024 citations. That single pushback re-shaped the project: rubric work is now plumbing, optimizer strategy selection is now the wedge. Without it we'd be pitching something AdaRubric already ate.
- Your sales pitch — "you give us an agent, we tell you how to measure its success and improve it" — compresses the entire product into one sentence with an implicit contract. That's landing-page copy the day it leaves your mouth.
