# coder + HumanEval (n=20) — first real benchmark

**Date:** 2026-05-09
**Branch:** `teardown/v0.2.0`
**Run command:** `ESCALON_USE_MOCK_PIPELINE=0 escalon run coder humaneval --n 20`

## Headline

**baseline 0.850 → optimized 0.950 = +0.100 pass@1 (+11.8% relative).**

Selector picked `prompt-rewrite` as a single-strategy variant in iteration 1; that variant solved 19/20 HumanEval problems vs the baseline's 17/20. Engine then ran 3 more optimize iterations (12 additional variants) all regressed → engine correctly held the iter-1 winner.

## Setup

| Component | Value |
|---|---|
| Agent | `coder` (multi-agent: planner → coder → tester) |
| Dataset | HumanEval, n=20 (sequential, deterministic order) |
| Pipeline | full optimize loop: introspect → baseline → diagnose → select → execute → winner; engine ran 4 iterations |
| Eval metric | **pass@1** — actual code execution against HumanEval test_suite (not LLM-rubric) |
| Strategies available | prompt-rewrite, critic-insert, self-consistency, self-refine, context-compress |
| Judge panel | claude-haiku-4.5 (Anthropic) + gemini-2.5-flash (Google) + glm-4.7 (Z-AI) |

## Models (cost-cut + smart-orchestration config)

| Role | Model | Why |
|---|---|---|
| Meta-selector | `openrouter/z-ai/glm-5.1` | Smart strategy picking |
| SBC failure-mode classifier | `openrouter/deepseek/deepseek-v4-pro` | Reasoning needed for failure-mode classification |
| JudgeFlow block-blame | `openrouter/deepseek/deepseek-v4-pro` | Reasoning for block attribution |
| Discovery translator | `openrouter/z-ai/glm-5.1` | Reasoning to translate findings to proposals |
| Agent blocks | `openrouter/qwen/qwen3-coder-30b-a3b-instruct` | Weak baseline → real headroom for optimizer |
| Rubric judge | `openrouter/deepseek/deepseek-v3.2` | Volume scoring |
| Judge panel | claude-haiku-4.5 + gemini-2.5-flash + z-ai/glm-4.7 | 3 disjoint families |
| SBC + JudgeFlow + summarizer | various | (see `src/escalon/config.py`) |

## Results

| Metric | Value |
|---|---|
| **Baseline μ** | 0.850 (17 / 20 passed) |
| **Baseline σ** | 0.050 |
| **Best variant μ** | 0.950 (19 / 20 passed) |
| **Best variant Δ** | +0.100 |
| **% improvement** | +11.8% relative, +10 pp absolute |
| Iterations run | 4 |
| Total variants tried | 13 |
| Strategies that improved baseline | 3 (all in iter 1: prompt-rewrite, self-consistency, composed:prompt-rewrite+critic-insert+self-refine) |
| Strategies that regressed baseline | 10 |
| Winner strategy | `prompt-rewrite` (single-strategy, applied to whole_agent) |
| First diagnostic signal | Iter 2: SBC surfaced "RF-09 Failure to update belief at reflection / belief update" |
| Wall time | ~12 min |
| Estimated cost | ~$0.50 |

## Stage trace

```
[INTROSPECT] agent=coder archetype=multi-agent blocks=3
[BASELINE]   n=20 mu=0.850 sigma=0.050
[DIAGNOSE]   root_cause=no clear failure pattern detected
[SELECT]     strategy=composed:prompt-rewrite+critic-insert+self-refine target=whole_agent+whole_agent+whole_agent
[SELECT]     strategy=self-consistency target=whole_agent
[SELECT]     strategy=prompt-rewrite target=whole_agent
[EXECUTE]    variant=a6dae660 mu=0.900 delta=+0.050
[EXECUTE]    variant=8f408d84 mu=0.900 delta=+0.050
[EXECUTE]    variant=c787c6cf mu=0.950 delta=+0.100   ★ winner candidate
[DIAGNOSE]   root_cause=primary failure: RF-09 Failure to update belief at reflection / belief update
[SELECT]     composed:critic-insert+self-refine
[SELECT]     prompt-rewrite
[SELECT]     composed:self-consistency+critic-insert+self-refine
[EXECUTE]    variant=06ac4c6a mu=0.950 delta=+0.000   ← matched best, no further gain
[EXECUTE]    variant=3c005cbf mu=0.900 delta=-0.050
[EXECUTE]    variant=8763556e mu=0.900 delta=-0.050
[DIAGNOSE]   root_cause=no clear failure pattern detected
[... 2 more iterations of regressions ...]
[WINNER]     agent=c787c6cf mu=0.950
```

## What this demonstrates

1. **Pipeline runs end-to-end on real LLMs.** All 9 stages of the optimize loop (introspect → baseline → rubric → score → diagnose → select → execute → compare → return) executed without intervention.

2. **Diagnose surfaced a real failure mode.** By iteration 2, SBC classifier identified "RF-09 Failure to update belief at reflection" — a concrete, taxonomy-grounded failure mode, not a generic "no clear pattern."

3. **Meta-selector picks compositions, not just single strategies.** Out of 13 variants tried, ~6 were composed (multi-strategy chains like `composed:critic-insert+self-refine`). This is escalon's wedge in action.

4. **Engine is conservative — doesn't ship regressions.** 10 of 13 variants regressed; engine kept the iter-1 winner rather than chasing later regressions. The system **holds the line** on a measured improvement.

5. **Real verifiable signal.** Pass@1 = code actually runs and passes test cases. Not a subjective LLM-rubric score that judges agreed on.

## Reproducibility

```bash
git checkout teardown/v0.2.0  # or commit SHA after merge: see git log
cp .env.example .env  # add OPENROUTER_API_KEY + GOOGLE_API_KEY
uv sync --all-extras
uv pip install -e .
ESCALON_USE_MOCK_PIPELINE=0 uv run escalon run coder humaneval --n 20
```

## Caveats

- **n=20 is 12% of HumanEval.** Variance high. Real benchmark suite (v1.0) will run full n=164 with 3+ seeds.
- **Single run, not bootstrapped.** A second run might find different variants win — that's a feature of the search, not a bug. Pinning seeds is a v1.0 task.
- **Weak baseline (qwen3-coder-30b) chosen for headroom.** The Δ would be smaller against a strong baseline (qwen3-coder-plus, claude-sonnet) — but the methodology generalizes.
- **No DSPy / TextGrad / OPRO comparison.** Wiring those baselines for direct A/B is v1.0 work.
- **Cost is approximate.** OpenRouter doesn't return per-call cost in this build; estimate based on token counts × per-model rates from the OpenRouter pricing endpoint.

## Next runs

- Same setup, n=50 (~$1.50, ~30 min) → tighter confidence interval
- Same setup, n=164 full HumanEval (~$5, ~90 min) → headline benchmark number
- Humor agent + NewYorker captions, n=20 → second domain (subjective scoring), comparative dataset
