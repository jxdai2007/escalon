# escalon

Architecture-aware meta-optimizer for LLM agents *(nod to Google's AlphaEvolve — next Greek letter after alpha, beta)*. Drop in any agent, escalon classifies its archetype, diagnoses where it's failing at the block level, vetoes inappropriate strategies via hardcoded rules, picks 2–3 likely-to-win optimizations from a library, runs them in parallel against a task-appropriate rubric scored by a 3-family judge panel, and returns the winner with full lineage.

**LA Hacks 2026 build.** 2 people, ~60 hours. Python 3.12 backend + Vite/React frontend.

---

## The wedge

Given `(agent, task)` → predict which optimization method wins. DSPy / TextGrad / OPRO / MCE / JudgeFlow / CASTER each apply a **fixed** method. None inspects the agent's architecture and failure mode and routes across method *families*. That meta-selector is the contribution.

## Two top-level workflows

The repo ships two related products that share the eval stack:

1. **Bake-off** — N×M matrix (phase 1 of every run). Compare a set of LLMs across the user's tasks; pick the winning baseline.
2. **Optimization loop** — single-agent optimize cycle (phase 2 of every run, runs against the bake-off winner). Run baseline → diagnose → pick strategies → execute → re-score → return winner. Streams events over SSE.

Both phases live behind a single front-end URL (`/runs/:id`), which auto-advances bake-off → loop. The backend keeps the two entities (`/api/bakeoffs/*` and `/api/loops/*`) separate; the frontend wraps them into one `Run`.

## Pipeline (the loop path)

```
INPUT: (agent_code, task_description, example_inputs)
  ↓
[1] Introspect       — classify archetype (solo / multi-agent / tool-heavy / RAG), extract arch profile
[2] Baseline         — run agent on eval batch
[3] Rubric           — AdaRubric generates task-specific criteria
[4] Score            — 3-family judge panel + tournament ranking
[5] Diagnose         — Architecture-Aware Eval component mapping + JudgeFlow-style block-blame
[6] ★ SELECT ★       — meta-selector picks 2–3 strategies from library based on (arch, failure_mode, blame)
[7] Execute          — run strategies in parallel
[8] Compare          — re-score each variant, pick winner
[9] Return           — (improved_agent, rubric, strategies_tried, winner, before/after)
```

Step 6 is the novelty. Steps 1–5 reuse 2026 SOTA as plumbing. `src/escalon/introspect/rules.py` enforces hardcoded FORBIDDEN rules that can override the meta-selector when a strategy is known-bad for the task class.

## Reference agents (built-in demo targets)

| Agent ref | Archetype | Demo dataset | File |
|---|---|---|---|
| `humor` | Solo (single block) | New Yorker captions (`data/humor_nyer.jsonl`) | `src/escalon/agents/humor_captioner.py` |
| `coder` | Multi-agent (planner → coder → tester) | HumanEval (`data/humaneval.jsonl`) | `src/escalon/agents/multi_agent_coder.py` |
| `rag` | Tool-heavy (ReAct + search/lookup) | HotpotQA (`data/hotpotqa.jsonl`) | `src/escalon/agents/react_rag.py` |

Custom agents are imported as JSON specs via the MCP `escalon.import_agent` tool.

## Strategy library (v0 — all 5 shipped)

| Strategy | What it does | FORBIDDEN when | File |
|---|---|---|---|
| `prompt-rewrite` | LLM rewrites block prompt from failure examples | — | `strategies/prompt_rewrite.py` |
| `critic-insert` | Adds a critic node downstream of failing block | — | `strategies/critic_insert.py` |
| `self-consistency` | N=3 samples + aggregation | no verifiable signal | `strategies/self_consistency.py` |
| `self-refine` | Block critiques + revises own output | math / verifiable-correctness | `strategies/self_refine.py` |
| `context-compress` | RECOMP-style summarization with `NO_CONTEXT` sentinel | multi-hop reasoning | `strategies/context_compress.py` |

v1 (stretch, not shipped): `retrieval-reformulate`, `topology-trim`, `debate`, `model-role-swap`, `tool-restrict`, `mce-context-evolve`.

## Stack

- Python 3.12 + uv, FastAPI + `sse-starlette`, SQLModel over SQLite (`escalon.sqlite` + `data/bakeoff.db`)
- 3-family judge panel via OpenRouter + direct Gemini SDK:
  - Anthropic `claude-sonnet-4-5` (judge / blocks)
  - Google `gemini-2.5-flash` (direct API)
  - OpenAI `gpt-4.1-mini` *or* DeepSeek (via OpenRouter)
- AdaRubric vendored at `vendor/AdaRubrics/`
- SBC replication vendored at `vendor/sbc-replication/` — taxonomy + judge prompt + 3,076 labeled traces
- Frontend: Vite + React 18 + TypeScript + react-router-dom + Zustand + TanStack Query (`escalon-web/`)
- MCP stdio server (`escalon-mcp`) exposes 10 tools

## Repository layout

```
src/escalon/
  agents/         — base + executor + 3 reference agents (humor, coder, rag)
  api/            — FastAPI app (main.py) + 5 routers (routes, loops, openrouter, reference_agents, bakeoff)
  bakeoff/        — config, storage, explorer (clone+shortlist), proposer (LLM tasks), runner, api router
  eval/           — rubric, judge_panel, council, tournament, diagnose, code_exec, openrouter_client, personas
  introspect/     — introspector, FORBIDDEN rules, meta-selector (with archetype fallback)
  loop/           — engine, real_pipeline, lineage, cost_meter, storage, events, spot_check, strategy_adapter
  orchestrator/   — runner + scores (ground-truth + rubric)
  strategies/     — 5 v0 strategies + base
  bench/          — random-sample benchmark harness (escalon bench CLI)
  matrix/         — cross-model × cross-task evaluation matrix (escalon matrix CLI)
  mcp/            — stdio MCP server + 10 tools
  cli.py          — `escalon {bench, matrix, mcp}` dispatcher
  config.py       — env-driven model routing + cost knobs

escalon-web/        — Vite/React frontend (see Frontend pages)
data/             — humaneval.jsonl, hotpotqa.jsonl, humor_nyer.jsonl + matching *_eval.json
docs/             — DESIGN.md, reading_list.md, ui-polish-plan.md
scripts/          — dogfood_*.py per stage, tier{1,2,3}_smoke.py, download_data.py
tests/            — pytest, ~30 test files (loop/, eval/, agents, strategies, api routes)
vendor/           — AdaRubrics + sbc-replication
runs/             — persisted run artifacts
papers/, refs/    — 2026 SOTA papers we ported
```

## API endpoints

FastAPI app: `escalon.api.main:app`. All routes mounted under `/api`.

### Legacy single-agent flow (`api/routes.py`)
```
GET  /api/healthz
POST /api/agents
POST /api/agents/{id}/baseline
POST /api/agents/{id}/diagnose
POST /api/agents/{id}/select-strategies
POST /api/agents/{id}/optimize        # SSE stream
GET  /api/agents/{id}/result
```

### Loops (`api/loops.py`) — long-running optimize sessions
```
POST   /api/loops                          # create
GET    /api/loops                          # list
GET    /api/loops/{loop_id}/tree
GET    /api/loops/{loop_id}/result
GET    /api/loops/{loop_id}/events         # SSE
GET    /api/loops/{loop_id}/nodes/{node_id}
POST   /api/loops/{loop_id}/start
POST   /api/loops/{loop_id}/pause
POST   /api/loops/{loop_id}/resume
POST   /api/loops/{loop_id}/halt
POST   /api/loops/{loop_id}/directive      # human-in-the-loop steering
POST   /api/loops/estimate-cost            # pre-flight
```

### Bake-offs (`bakeoff/api.py`) — N×M matrix
```
POST   /api/bakeoffs                       # create + background propose
GET    /api/bakeoffs                       # list
GET    /api/bakeoffs/{id}
PATCH  /api/bakeoffs/{id}/tasks            # edit proposed task list
POST   /api/bakeoffs/{id}/run              # background N×M execution
GET    /api/bakeoffs/{id}/matrix
GET    /api/bakeoffs/{id}/cell?task_id=&model=
POST   /api/bakeoffs/{id}/halt
```

### Reference data + utility
```
GET    /api/reference-agents
GET    /api/datasets/match?task=...
POST   /api/datasets/match
GET    /api/openrouter/models              # 1h TTL cache
```

## Frontend pages

`escalon-web/` is a Vite SPA. Routes from `src/App.tsx`:

| Path | Purpose |
|---|---|
| `/` | Home — project overview, papers, single CTA |
| `/runs` | Live monitor — running + paused runs |
| `/runs/past` | History — finished, halted, errored runs |
| `/runs/new` | Unified 4-step wizard (input · rubric · calibrate · models+confirm) |
| `/runs/:id` | Auto-advance viewer (phase 1 bake-off matrix → phase 2 optimization tree) |
| `/agents` | Reference agent catalog |

Old paths (`/loops/*`, `/sim/*`, `/strategies`, `/rubrics`, `/start`, `/about`, `/bakeoff/*`) redirect to the new IA. See `docs/superpowers/specs/2026-04-25-ui-simplification-design.md`.

## Setup

```bash
# Backend
uv sync
cp .env.example .env       # fill OPENROUTER_API_KEY, GOOGLE_API_KEY (and optionally GEMINI_API_KEY, HF_TOKEN)
uv run uvicorn escalon.api.main:app --reload

# Frontend (separate terminal)
cd escalon-web
npm install
npm run dev                # Vite dev server, talks to :8000 via src/lib/api.ts
```

Vendored deps (clone separately if missing):
```bash
git clone https://github.com/alphadl/AdaRubrics vendor/AdaRubrics
# sbc-replication ships in-tree
```

## Environment variables

Copy `.env.example` → `.env`. Required:

- `OPENROUTER_API_KEY` — gateway for all Anthropic models + 3rd-family judge
- `GOOGLE_API_KEY` (or `GEMINI_API_KEY`) — direct Gemini judge

Optional: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `HF_TOKEN`.

Model routing (override defaults): `ESCALON_MODEL_RUBRIC_GEN`, `ESCALON_MODEL_RUBRIC_EVAL`, `ESCALON_MODEL_DIAGNOSE`, `ESCALON_MODEL_SELECTOR`, `ESCALON_MODEL_STRATEGY`, `ESCALON_MODEL_CODEGEN`, `ESCALON_JUDGE_PANEL`.

Knobs: `ESCALON_USE_MOCK_PIPELINE` (set to `1` to skip real LLM calls), `ESCALON_MAX_TOTAL_USD_PER_LOOP`, `ESCALON_LLM_CONCURRENCY`, `ESCALON_LLM_RETRY_MAX`, `ESCALON_LLM_TIMEOUT_SEC`. Storage: `ESCALON_DB_PATH`, `ESCALON_TRACE_DIR`.

## CLI

Console entry points (from `pyproject.toml`):

```bash
escalon bench  --n 10                  # random-sample benchmark
escalon matrix --suites humaneval,hotpotqa,humor
escalon mcp                            # MCP stdio server (registers 10 tools)
escalon-mcp / escalon-bench / escalon-matrix    # direct aliases
```

The MCP server exposes: `escalon.list_reference_agents`, `escalon.register_agent`, `escalon.import_agent`, `escalon.diagnose`, `escalon.select`, `escalon.optimize`, `escalon.bench`, `escalon.matrix`, `escalon.replay`, `escalon.rerun`.

## Scripts (`scripts/`)

- `dogfood_*.py` — one smoke-runner per pipeline stage (rubric_gen, rubric_eval, judge_panel, tournament, diagnose, selector, agents, client, integration)
- `tier{1,2,3}_smoke.py` — increasing-cost end-to-end sanity checks
- `download_data.py` — pulls HumanEval / HotpotQA / humor datasets into `data/`
- `resample_humaneval_hard.py` — filters HumanEval to the harder subset
- `fetch_papers.sh`, `scrape_modal_brand.sh` — helpers

## Tests

```bash
uv run pytest
```

~30 test files in `tests/`. Notable: `test_api_routes.py`, `test_loop_*`, `test_judge_panel_parser.py`, `test_strategy_*.py`, `test_introspector.py`, `test_selector.py`, `test_react_rag_meta.py`, `test_code_exec.py`. SQLite fixtures in `tests/loop/conftest.py`.

## 2026 papers ported / used

- [AdaRubric (2603.21362)](https://arxiv.org/abs/2603.21362) — vendored
- [JAF Judge Agent Forest (2601.22269)](https://arxiv.org/abs/2601.22269)
- [ArenaRL (2601.06487)](https://arxiv.org/abs/2601.06487)
- [JudgeFlow (2601.07477)](https://arxiv.org/abs/2601.07477)
- [Architecture-Aware Eval Metrics (2601.19583)](https://arxiv.org/abs/2601.19583)
- [CASTER (2601.19793)](https://arxiv.org/abs/2601.19793) — closest prior art; cite + differentiate

Full reading list: `docs/reading_list.md`.
