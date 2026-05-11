# escalon

architecture-aware meta-optimizer for llm agents. drop in any agent, escalon classifies its archetype, diagnoses block-level failure, vetoes inappropriate optimization strategies, picks 2–3 likely-to-win optimizations from a library, runs them in parallel against a task-appropriate rubric scored by a 3-family judge panel, and returns the winner with full lineage.

## the wedge

given `(agent, task)` → predict which optimization method wins. dspy, textgrad, opro, mce, judgeflow, and caster each apply a **fixed** method. none inspects the agent's architecture and failure mode and routes across method *families*. escalon does that meta-selection — it picks the *method class* before applying any method.

## results (v0.2.0)

| agent | dataset | n | metric | baseline | optimized | Δ | winning strategy |
|---|---|---|---|---|---|---|---|
| `coder` | HumanEval | 20 | pass@1 | 0.850 | **0.950** | **+10.0pp / +11.8%** | `prompt-rewrite` (single) |
| `humor` | NewYorker | 20 | rubric μ | 0.559 | **0.609** | **+5.0pp / +8.9%** | `composed:context-compress+critic-insert+self-refine` |

cross-domain finding: meta-selector picks *different* winning strategies per domain (single-strategy for code, composed multi-strategy chain for humor). SBC failure-mode classifier surfaces *different* taxonomy hits (RF-09 belief-update for code, RF-08 evidential insufficiency for humor). same library, different picks per (archetype × failure_mode) — exactly what the wedge claims.

full per-run writeups: [coder](docs/benchmarks/2026-05-09-coder-humaneval-n20.md) · [humor](docs/benchmarks/2026-05-10-humor-newyorker-n20.md).

## pipeline

```
INPUT: (agent_code, task_description, example_inputs)
  ↓
[1] INTROSPECT   — classify archetype (solo / multi-agent / tool-heavy / RAG)
[2] BASELINE     — run agent on eval batch
[3] RUBRIC       — AdaRubric generates task-specific criteria
[4] SCORE        — 3-family judge panel + tournament ranking
[5] DIAGNOSE     — Architecture-Aware Eval block-blame (SBC + JudgeFlow)
[6] SELECT       ★ meta-selector picks 2–3 strategies (the wedge)
[7] EXECUTE      — run picked strategies in parallel
[8] COMPARE      — re-score variants, pick winner
[9] RETURN       — improved agent + full lineage
```

step 6 is the contribution. steps 1–5 reuse 2026 SOTA as plumbing. `src/escalon/introspect/rules.py` enforces hardcoded FORBIDDEN rules that veto strategies known-bad for a task class (e.g. context-compress on multi-hop reasoning).

## try it yourself

three levels for an external reviewer. all assume `python 3.12` and `uv` installed.

### 1. skim only (60 sec)

read this README + [`docs/benchmarks/2026-05-09-coder-humaneval-n20.md`](docs/benchmarks/2026-05-09-coder-humaneval-n20.md) for the full coder run trace. nothing to install.

### 2. quickstart smoke (5 min, no API keys)

```bash
git clone https://github.com/jxdai2007/escalon.git
cd escalon
uv sync
uv pip install -e .
uv run escalon run humor humor_nyer --n 5
```

uses the **mock pipeline** (no LLM calls). expected output, ~5 sec:

```
[INTROSPECT] agent=humor archetype=solo blocks=1
[BASELINE]   n=5 mu=0.900 sigma=0.000
[DIAGNOSE]   root_cause=demo
[SELECT]     strategy=prompt-rewrite target=captioner
[EXECUTE]    variant=cli-humor-root+ mu=0.900 delta=+0.000
[WINNER]     agent=cli-humor-root mu=0.900
```

confirms: install works, CLI works, pipeline stages execute, output format readable. `uv run pytest tests/ -q` runs 670+ tests in ~2 min — same kind of confirmation deeper.

### 3. reproduce the headline (~12 min, ~$0.50)

requires API keys. `OPENROUTER_API_KEY` covers all judge models + agent blocks; `GOOGLE_API_KEY` is for the gemini direct path (cheaper than routing through OpenRouter).

```bash
cp .env.example .env
$EDITOR .env
# set OPENROUTER_API_KEY=sk-or-v1-...
# set GOOGLE_API_KEY=AIza...

set -a; source .env; set +a
ESCALON_USE_MOCK_PIPELINE=0 uv run escalon run coder humaneval --n 20
```

real LLM end-to-end. produces the headline coder result (0.850 → 0.950 pass@1, ±variance). full trace + caveats in [`docs/benchmarks/2026-05-09-coder-humaneval-n20.md`](docs/benchmarks/2026-05-09-coder-humaneval-n20.md).

## strategy library

| strategy | what it does | FORBIDDEN when |
|---|---|---|
| `prompt-rewrite` | LLM rewrites block prompt from failure examples | — |
| `critic-insert` | adds a critic node downstream of failing block | — |
| `self-consistency` | N=3 samples + aggregation | no verifiable output signal |
| `self-refine` | block critiques + revises own output | math / verifiable correctness |
| `context-compress` | RECOMP-style summarization with `NO_CONTEXT` sentinel | multi-hop reasoning |

all 5 ship in v0.2.0. selector composes them (e.g. `composed:critic-insert+self-refine`) when single strategies underperform. full reference: [`docs/strategies.md`](docs/strategies.md).

## judge panel

3 disjoint families for grading:

| family | model | role |
|---|---|---|
| anthropic | `claude-haiku-4.5` | block-level critique + criterion grading |
| google | `gemini-2.5-flash` | independent grader (direct API for cost) |
| z-ai | `glm-4.7` | third grader / tie-breaker |

orchestration uses smarter reasoning models:

| role | model |
|---|---|
| meta-selector | `glm-5.1` |
| SBC failure-mode classifier | `deepseek-v4-pro` |
| JudgeFlow block-blame | `deepseek-v4-pro` |
| AdaRubric eval | `deepseek-v3.2` |
| coder agent blocks | `qwen3-coder-30b-a3b-instruct` |

tournament aggregation. AdaRubric for task-specific criteria. SBC replication for judge calibration. full config in [`src/escalon/config.py`](src/escalon/config.py); reasoning in [`docs/judges.md`](docs/judges.md).

## reference agents

| agent | archetype | dataset | source |
|---|---|---|---|
| `humor` | solo (single block) | `data/humor_nyer.jsonl` (NewYorker captions) | [`humor_captioner.py`](src/escalon/agents/humor_captioner.py) |
| `coder` | multi-agent (planner → coder → tester) | `data/humaneval.jsonl` | [`multi_agent_coder.py`](src/escalon/agents/multi_agent_coder.py) |
| `rag` | tool-heavy (ReAct + search) | `data/hotpotqa.jsonl` | [`react_rag.py`](src/escalon/agents/react_rag.py) |

custom agents are imported as JSON specs via the FastAPI backend (`escalon serve` then POST `/api/agents`).

## architecture

9-stage pipeline diagram + per-stage module map: [`docs/architecture.md`](docs/architecture.md).

## tests

670+ pytest tests covering:

- pipeline integration (loop engine, real_pipeline, orchestrator runner)
- agent runners (humor, coder, rag) including HumanEval test execution
- 5 strategies (prompt-rewrite, critic-insert, self-consistency, self-refine, context-compress)
- 3-family judge panel parsing + tournament aggregation
- selector + FORBIDDEN rules + meta-selection
- introspector (archetype classification)
- CLI dispatch + subprocess smoke + repo hygiene

run all: `uv run pytest tests/ -q` (~2 min). subprocess smoke alone: `uv run pytest tests/cli/test_cli_smoke.py -v` (~3 sec).

## repository layout

```
src/escalon/
  agents/         3 reference agents (humor, coder, rag) + base + executor
  api/            FastAPI app — used by escalon serve
  bakeoff/        N×M model-x-task matrix (FastAPI-only in v0.2.0)
  eval/           rubric, judge_panel, council, tournament, diagnose, code_exec
  introspect/     introspector, FORBIDDEN rules, meta-selector
  loop/           engine (run_loop), real_pipeline, mock_pipeline, lineage, storage
  orchestrator/   simpler runner + score functions
  strategies/     5 v0 strategies + base
  cli.py          escalon CLI entry point (dispatch table)
  cli_format.py   stage-line ANSI formatter
  config.py       model routing + tunable knobs
data/             humaneval.jsonl, hotpotqa.jsonl, humor_nyer.jsonl + matching _eval.json
docs/             architecture, strategies, judges, benchmarks, cli reference
docs/benchmarks/  per-run writeups with full traces
tests/            pytest — pipeline, agents, strategies, eval, CLI, repo hygiene
examples/         single-file runnable scripts: run_humor.py, run_coder.py, run_rag.py
vendor/           AdaRubrics + sbc-replication (cloned via scripts/setup_vendor.sh)
```

## stack

python 3.12 · uv · FastAPI + sse-starlette · SQLModel over SQLite · OpenRouter (judges + agent blocks) · Google Gemini direct (cost). no node, no docker, no database setup required.

## citations (papers ported)

| paper | what escalon uses |
|---|---|
| AdaRubric | task-adaptive rubric generation (steps 3, 4) |
| JudgeFlow | block-level blame propagation (step 5) |
| ArenaRL | tournament-style judge aggregation (step 4) |
| Architecture-Aware Eval | archetype-conditioned diagnostic (steps 1, 5) |
| JAF | judge-as-function calibration |
| CASTER | strategy composition (selector compositions) |

contribution beyond the ports: meta-selection across optimizer *families* (step 6), informed by archetype + failure_mode + FORBIDDEN rules. full reading list in `papers/` and `refs/`.

## roadmap

[`ROADMAP.md`](ROADMAP.md). v1.0 plans: full HumanEval n=164 benchmark suite with seeds + DSPy/OPRO direct A/B comparison; MCP stdio server; standalone `escalon matrix` + `escalon export` CLIs; expanded strategy library; reproducibility manifest.

[`CHANGELOG.md`](CHANGELOG.md) for v0.2.0 release notes.

## authors

- **Jollen Dai** ([@jxdai2007](https://github.com/jxdai2007)) — primary maintainer
- **Lyric Hagen** — hackathon co-founder

started as a 2-person LA Hacks 2026 build; continued by Jollen.

## license

MIT — see [`LICENSE`](LICENSE).
