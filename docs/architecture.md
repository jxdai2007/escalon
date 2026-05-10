# Architecture

escalon is a 9-stage pipeline. Each stage is a Python module; stages communicate via a shared run-state object persisted to SQLite (`runs/<id>/`).

## Pipeline

```
INPUT: (agent_code, task_description, example_inputs)
  ↓
[1] INTROSPECT   — classify archetype (solo / multi-agent / tool-heavy / RAG)
  ↓
[2] BASELINE     — run agent on eval batch, collect raw outputs
  ↓
[3] RUBRIC       — AdaRubric generates task-specific scoring criteria
  ↓
[4] SCORE        — 3-family judge panel + tournament ranking
  ↓
[5] DIAGNOSE     — Architecture-Aware Eval block-blame
  ↓
[6] SELECT       — meta-selector picks 2-3 strategies (the wedge)
  ↓
[7] EXECUTE      — run picked strategies in parallel
  ↓
[8] COMPARE      — re-score variants, pick winner
  ↓
[9] RETURN       — improved agent + lineage + before/after
```

Stage 6 is the contribution. Stages 1-5 reuse 2026 SOTA as plumbing.

## Module map

| Stage | Module | Entry function |
|---|---|---|
| Introspect | `src/escalon/introspect/introspector.py` | classify archetype |
| Baseline | `src/escalon/orchestrator/runner.py` | `run_baseline(...)` |
| Rubric | `src/escalon/eval/rubric.py` | `FALLBACK_RUBRICS` + AdaRubric generation |
| Score | `src/escalon/eval/judge_panel.py` + `tournament.py` | 3-family scoring |
| Diagnose | `src/escalon/eval/diagnose.py` | block-blame propagation |
| **Select** | `src/escalon/introspect/selector.py` | `select_strategies(...)` |
| Execute | `src/escalon/strategies/*.py` (5 files) | each strategy: `apply(...)` |
| Compare | `src/escalon/orchestrator/runner.py` | `run_variants(...)` |
| Return | `src/escalon/loop/storage.py` | `persist_run(...)` |

## State + persistence

- Run state: `runs/<id>/spec.json` + `runs/<id>/lineage.jsonl` + `runs/<id>/scores.json`
- Schema: `src/escalon/loop/schema.sql` (SQLite via SQLModel)
- Events: `src/escalon/loop/events.py` (typed event log; consumed by SSE backend or CLI)

## Two top-level workflows

1. **Bake-off** (`src/escalon/bakeoff/`) — N x M model x task matrix; produces a winning baseline model.
2. **Optimize loop** (`src/escalon/loop/`) — single-agent optimize cycle against a fixed baseline.

In v0.2.0, the CLI exposes the optimize loop via `escalon run` (mock pipeline by default — no API keys required). The bake-off path is available via the FastAPI backend (`escalon serve` then POST `/api/bakeoffs`); standalone CLI bake-off is on the v1.0 roadmap.
