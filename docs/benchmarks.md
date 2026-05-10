# Benchmarks

## Headline results (v0.2.0)

| Agent | Dataset | n | Metric | Baseline | Optimized | Δ | Winning strategy | Run |
|---|---|---|---|---|---|---|---|---|
| `coder` | HumanEval | 20 | pass@1 | 0.850 (17/20) | **0.950 (19/20)** | **+0.100 (+11.8%)** | `prompt-rewrite` (single) | [details](benchmarks/2026-05-09-coder-humaneval-n20.md) |
| `humor` | NewYorker | 20 | rubric μ | 0.559 | **0.609** | **+0.050 (+8.9%)** | `composed:context-compress+critic-insert+self-refine` | [details](benchmarks/2026-05-10-humor-newyorker-n20.md) |

**Cross-domain finding**: the meta-selector picks *different* winning strategies across domains (single `prompt-rewrite` for code; composed multi-strategy chain for humor), and the SBC failure-mode classifier surfaces *different* taxonomy hits (RF-09 belief-update failure for code; RF-08 evidential insufficiency for humor). The wedge — architecture-aware meta-selection across optimizer families — is producing domain-specific behavior, not blindly applying the same trick.

> **Status (v0.2.0):** one real headline result above; standardized benchmark suite (full HumanEval n=164 with seeds + DSPy/OPRO direct comparison) is the v1.0 milestone (see `ROADMAP.md`).

## What's here today

The repo ships with three reference (agent, dataset) pairs you can run end-to-end:

| Agent | Dataset | Sample script |
|---|---|---|
| `humor` | `data/humor_nyer.jsonl` (New Yorker captions) | `examples/run_humor.py` |
| `coder` | `data/humaneval.jsonl` | `examples/run_coder.py` |
| `rag` | `data/hotpotqa.jsonl` | `examples/run_rag.py` |

Run `escalon run <agent> <task> --n 5` to see the full pipeline emit (mock evaluator/diagnose/picker/applier — no API keys required).

To run with real LLM judges, set `ESCALON_USE_MOCK_PIPELINE=0` and provide `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, `OPENROUTER_API_KEY`.

## What's coming in v1.0

- Standardized benchmark harness with deterministic seeds and CI integration
- Public leaderboard JSON format
- Reproducibility manifest (model versions, prompt hashes, rubric hashes)
- Comparison tables: escalon vs DSPy / TextGrad / OPRO baselines on the same (agent, task) pairs

## How to add a benchmark today

1. Drop a JSONL dataset into `data/`.
2. Add a matching `_eval.json` with the eval split.
3. Implement an agent in `src/escalon/agents/` matching `BaseAgent`.
4. Run `escalon bench <agent> <task> --n N` to get the baseline mean.

<!-- TODO(v1.0): replace this entire doc with real numbers + CI-pinned reproducibility harness. -->
