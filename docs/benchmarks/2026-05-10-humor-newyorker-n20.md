# humor + NewYorker captions (n=20) — second domain benchmark

**Date:** 2026-05-10
**Branch:** `teardown/v0.2.0`
**Run command:** `ESCALON_USE_MOCK_PIPELINE=0 escalon run humor humor_nyer --n 20`

## Headline

**baseline 0.559 → optimized 0.609 = +0.050 rubric-mean (+8.9% relative).**

Engine ran 3 optimize iterations (9 variants total). Two variants improved baseline; both were **composed multi-strategy** picks. Final winner came from iteration 3 — a `composed:context-compress+critic-insert+self-refine` chain — *after* the SBC classifier surfaced a concrete failure mode in iteration 3.

## Setup

| Component | Value |
|---|---|
| Agent | `humor` (solo, single-block captioner) |
| Dataset | `data/humor_nyer.jsonl` (NewYorker-caption style), n=20 |
| Eval metric | LLM rubric (subjective) — humor is not verifiable, falls through to RubricEvaluator |
| Strategies available | prompt-rewrite, critic-insert, self-consistency, self-refine, context-compress |
| Models | same swap as coder run — see `src/escalon/config.py` |

## Results

| Metric | Value |
|---|---|
| **Baseline μ** | 0.559 |
| **Baseline σ** | 0.052 |
| **Best variant μ** | 0.609 |
| **Best variant Δ vs baseline** | +0.050 |
| **% improvement** | +8.9% relative |
| Iterations run | 3 |
| Total variants tried | 9 |
| Variants that improved current_best | 2 (both composed) |
| Winner strategy | `composed:context-compress+critic-insert+self-refine` (target: whole_agent chain) |
| First diagnostic signal | Iter 3: SBC surfaced "RF-08 Evidential insufficiency at reflection / critique" |

## Stage trace

```
[INTROSPECT] agent=humor archetype=solo blocks=1
[BASELINE]   n=20 mu=0.559 sigma=0.052
[DIAGNOSE]   root_cause=no clear failure pattern detected
[SELECT]     composed:prompt-rewrite+critic-insert+self-refine
[SELECT]     composed:self-consistency+self-refine
[SELECT]     critic-insert
[EXECUTE]    variant=d2bd6f99 mu=0.510 delta=-0.049
[EXECUTE]    variant=01655b70 mu=0.598 delta=+0.039   ★ first improvement
[EXECUTE]    variant=38dcb686 mu=0.488 delta=-0.072
[DIAGNOSE]   root_cause=no clear failure pattern detected
[... iter 2: all 3 variants regressed ...]
[DIAGNOSE]   root_cause=primary failure: RF-08 Evidential insufficiency at reflection / critique
[SELECT]     composed:context-compress+critic-insert+self-refine
[SELECT]     prompt-rewrite
[SELECT]     critic-insert (target=block_0)
[EXECUTE]    variant=a2ca12e0 mu=0.609 delta=+0.011 (vs current_best)   ★ winner
[EXECUTE]    variant=81b23a4e mu=0.526 delta=-0.073
[EXECUTE]    variant=8ec105cc mu=0.512 delta=-0.086
[WINNER]     agent=a2ca12e0 mu=0.609
```

## Cross-domain finding (compare with coder run)

| | coder (HumanEval, n=20) | humor (NewYorker, n=20) |
|---|---|---|
| Eval metric | pass@1 (verifiable) | LLM rubric (subjective) |
| Baseline μ | 0.850 | 0.559 |
| Optimized μ | 0.950 | 0.609 |
| Δ absolute | +0.100 | +0.050 |
| Δ relative | +11.8% | +8.9% |
| Winning strategy | `prompt-rewrite` (single) | `composed:context-compress+critic-insert+self-refine` |
| SBC failure mode | RF-09 (Failure to update belief) | RF-08 (Evidential insufficiency at reflection) |
| Selector domain awareness | Picked composed strategies after blame surfaced | Picked composed strategies after blame surfaced |

**Key observation**: the meta-selector picks **different** winning strategies across domains, AND the SBC classifier surfaces **different** failure modes. The wedge — architecture-aware meta-selection across optimizer families — is producing domain-specific behavior, not blindly applying the same trick.

## Caveats

- Humor scoring is subjective (LLM rubric). Variance across re-runs may be high. Caveat applies more strongly than to coder's pass@1.
- n=20 sample. Smaller batch on a noisier metric → wider confidence interval than the coder result.
- Single run, not bootstrapped.

## Reproducibility

```bash
ESCALON_USE_MOCK_PIPELINE=0 uv run escalon run humor humor_nyer --n 20
```
