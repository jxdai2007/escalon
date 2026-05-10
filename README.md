# escalon

architecture-aware meta-optimizer for llm agents. drop in any agent, escalon classifies its archetype, diagnoses block-level failure, vetoes inappropriate optimization strategies, picks 2–3 likely-to-win optimizations from a strategy library, runs them in parallel against a task-appropriate rubric scored by a 3-family judge panel, and returns the winner with full lineage.

## the wedge

given `(agent, task)` → predict which optimization method wins. dspy, textgrad, opro, mce, judgeflow, and caster each apply a **fixed** method. none inspects the agent's architecture and failure mode and routes across method *families*. that meta-selector is the contribution.

## results (v0.2.0)

| agent | dataset | n | metric | baseline | optimized | Δ | winning strategy |
|---|---|---|---|---|---|---|---|
| `coder` | HumanEval | 20 | pass@1 | 0.850 | **0.950** | **+10.0pp / +11.8%** | `prompt-rewrite` (single) |
| `humor` | NewYorker | 20 | rubric μ | 0.559 | **0.609** | **+5.0pp / +8.9%** | `composed:context-compress+critic-insert+self-refine` |

cross-domain: meta-selector picks *different* winning strategies per domain; SBC classifier surfaces *different* failure modes (RF-09 belief-update for code, RF-08 evidential insufficiency for humor). same library, different picks per archetype × failure_mode. full writeups: [coder](docs/benchmarks/2026-05-09-coder-humaneval-n20.md) · [humor](docs/benchmarks/2026-05-10-humor-newyorker-n20.md).

## pipeline

```
INPUT: (agent_code, task_description, example_inputs)
  ↓
[1] INTROSPECT   — classify archetype (solo / multi-agent / tool-heavy / RAG)
[2] BASELINE     — run agent on eval batch
[3] RUBRIC       — AdaRubric generates task-specific criteria
[4] SCORE        — 3-family judge panel + tournament ranking
[5] DIAGNOSE     — Architecture-Aware Eval block-blame
[6] SELECT       ★ meta-selector picks 2–3 strategies (the wedge)
[7] EXECUTE      — run picked strategies in parallel
[8] COMPARE      — re-score variants, pick winner
[9] RETURN       — improved agent + full lineage
```

## quickstart

```bash
git clone https://github.com/jxdai2007/escalon.git
cd escalon
uv sync
uv pip install -e .
uv run escalon run humor humor_nyer --n 5
```

default mode runs against a mock pipeline (no api keys required). expected output:

```
[INTROSPECT] agent=humor archetype=solo blocks=1
[BASELINE] n=5 mu=0.900 sigma=0.000
[DIAGNOSE] root_cause=demo
[SELECT] strategy=prompt-rewrite target=captioner
[EXECUTE] variant=cli-humor-root+ mu=0.900 delta=+0.000
[DIAGNOSE] root_cause=demo
[SELECT] strategy=prompt-rewrite target=captioner
[WINNER] agent=cli-humor-root mu=0.900
```

for the real-LLM optimize loop (used to produce the headline results above):

```bash
export OPENROUTER_API_KEY=...    # required
export GOOGLE_API_KEY=...        # required (gemini-2.5-flash judge)
ESCALON_USE_MOCK_PIPELINE=0 uv run escalon run coder humaneval --n 20
```

full cli reference: [`docs/cli.md`](docs/cli.md).

## strategy library

| strategy | what it does | FORBIDDEN when |
|---|---|---|
| `prompt-rewrite` | LLM rewrites block prompt from failure examples | — |
| `critic-insert` | adds a critic node downstream of failing block | — |
| `self-consistency` | N=3 samples + aggregation | no verifiable output signal |
| `self-refine` | block critiques + revises own output | math / verifiable correctness |
| `context-compress` | RECOMP-style summarization with `NO_CONTEXT` sentinel | multi-hop reasoning |

full reference: [`docs/strategies.md`](docs/strategies.md).

## judge panel

3 disjoint families: `claude-haiku-4.5` (anthropic) + `gemini-2.5-flash` (google) + `z-ai/glm-4.7` (z-ai). tournament aggregation. AdaRubric for task-specific criteria. SBC replication for judge calibration. orchestration uses smarter reasoning models (`glm-5.1` selector + `deepseek-v4-pro` SBC/blame). see [`docs/judges.md`](docs/judges.md) and [`src/escalon/config.py`](src/escalon/config.py).

## reference agents

| agent | archetype | dataset | source |
|---|---|---|---|
| `humor` | solo (single block) | `data/humor_nyer.jsonl` | `src/escalon/agents/humor_captioner.py` |
| `coder` | multi-agent (planner → coder → tester) | `data/humaneval.jsonl` | `src/escalon/agents/multi_agent_coder.py` |
| `rag` | tool-heavy (ReAct + search) | `data/hotpotqa.jsonl` | `src/escalon/agents/react_rag.py` |

## architecture

pipeline diagram + module map: [`docs/architecture.md`](docs/architecture.md).

## benchmarks

v0.2.0 ships two real measured optimization runs (coder/HumanEval pass@1 + humor/NewYorker rubric — see [results](#results-v020)). a standardized full benchmark suite (n=164 HumanEval, multiple seeds, DSPy/OPRO direct A/B) is the v1.0 milestone — see [`docs/benchmarks.md`](docs/benchmarks.md).

## stack

- python 3.12, uv, FastAPI + `sse-starlette`, SQLModel over SQLite
- 3-family judge panel via openrouter + direct gemini sdk
- AdaRubric vendored at `vendor/AdaRubrics/`
- SBC replication vendored at `vendor/sbc-replication/`

## citations (papers ported)

- AdaRubric — task-adaptive rubric generation
- JudgeFlow — block-level blame propagation
- ArenaRL — tournament-style judge aggregation
- Architecture-Aware Eval — archetype-conditioned diagnostic
- JAF — judge-as-function calibration
- CASTER — strategy composition

see `papers/` and `refs/` for the full reading list.

## roadmap

[`ROADMAP.md`](ROADMAP.md) — v1.0 plans: public benchmark suite, MCP stdio server, standalone bake-off + export CLIs, expanded strategy library, reproducibility manifest.

## authors

- **Jollen Dai** ([@jxdai2007](https://github.com/jxdai2007)) — primary maintainer
- **Lyric Hagen** — hackathon co-founder

started as a 2-person LA Hacks 2026 build; continued by Jollen.

## license

MIT — see [`LICENSE`](LICENSE).
