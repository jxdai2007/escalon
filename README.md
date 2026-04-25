# gamma

Architecture-aware meta-optimizer for LLM agents *(nod to Google's AlphaEvolve — next Greek letter after alpha, beta)*. Drag in any agent, diagnose the failure mode at the component level, auto-pick 2–3 optimization strategies from a library, run them, return the winner.

**LA Hacks 2026 build.** 2 people, ~60 hours.

---

## The claim

Given `(agent, task)` → predict which optimization method wins. Every auto-optimization framework today (DSPy, TextGrad, OPRO, MCE, JudgeFlow, CASTER) applies a **fixed** method. None inspects agent architecture + failure mode and selects across method families. That meta-layer is the contribution.

## Architecture

```
INPUT: (agent_code, task_description, example_inputs)
  ↓
[1] Introspect       — classify archetype (solo / multi-agent / tool-heavy / RAG), extract arch profile
[2] Baseline         — run agent on eval batch
[3] Rubric           — AdaRubric generates task-specific criteria
[4] Score            — JAF panel of judges + ArenaRL tournament ranking
[5] Diagnose         — Architecture-Aware Eval component mapping + JudgeFlow block-blame
[6] ★ SELECT ★       — meta-selector picks 2–3 strategies from library based on (arch, failure_mode, blame)
[7] Execute          — run strategies in parallel
[8] Compare          — re-score each variant, pick winner
[9] Return           — (improved_agent, rubric, strategies_tried, winner, before/after)
```

Step 6 is the novelty. Steps 1–5 reuse 2026 SOTA as plumbing.

## Reference agents (demo targets)

| # | Archetype | Task | Baseline | Anchor |
|---|---|---|---|---|
| 1 | Solo LLM | Humor caption on New Yorker cartoons | Claude Opus direct | JAF + GTVH + BT vs. dataset human votes |
| 2 | Multi-agent | Code gen on HumanEval | 3-agent planner→coder→tester (Sonnet) | pass@1 via unit tests + AdaRubric |
| 3 | Tool-heavy | HotpotQA multi-hop | ReAct loop (Sonnet) with search + lookup | exact-match + AdaRubric |

## Strategy library (v0 — must ship, 5 strategies)

| Strategy | What it does | Hardcoded forbidden when |
|---|---|---|
| `prompt-rewrite` | LLM rewrites block prompt from failure examples (iterable for block-optimize behavior) | — (always safe) |
| `critic-insert` | Add critic node downstream of failing block | — (always safe) |
| `self-consistency` | N=3 samples + aggregation | no verifiable signal (subjective tasks) |
| `self-refine` | Block critiques + revises own output | math / verifiable-correctness tasks (paper: 0% gain) |
| `context-compress` | RECOMP-style summarization with `NO_CONTEXT` sentinel | multi-hop reasoning (paper: faithfulness 80→67%) |

Hardcoded rules in `src/gamma/introspect/rules.py` override the meta-selector's picks when a strategy is forbidden for the task.

## Strategy library (v1 — stretch)

`retrieval-reformulate`, `topology-trim`, `debate`, `model-role-swap`, `tool-restrict`, `mce-context-evolve`.

## Stack

- Python 3.12 + uv
- FastAPI + SSE for the API
- SQLite for trace storage
- **3-family judge panel (PoLL + MT-Bench position-swap):**
  - Anthropic `claude-sonnet-4-5` (via OpenRouter or direct SDK)
  - Google `gemini-2.5-flash` (direct Gemini SDK, hackathon judge key)
  - OpenAI `gpt-4.1-mini` OR DeepSeek `deepseek-chat` (via OpenRouter)
- AdaRubric vendored at `vendor/AdaRubrics/` — devs clone separately
- SBC replication vendored at `vendor/sbc-replication/` — provides taxonomy + judge prompt + 3,076 labeled traces
- Frontend: custom React (teammate owns, via Claude Design)

## API contract

Six endpoints. See `docs/api.md` (to be written) or the fastapi routes in `src/gamma/api/`.

```
POST /api/agents
POST /api/agents/{id}/baseline
POST /api/agents/{id}/diagnose
POST /api/agents/{id}/select-strategies
POST /api/agents/{id}/optimize        # SSE stream
GET  /api/agents/{id}/result
```

## 2026 papers we're porting / using

- [AdaRubric (2603.21362)](https://arxiv.org/abs/2603.21362) — code: github.com/alphadl/AdaRubrics
- [JAF Judge Agent Forest (2601.22269)](https://arxiv.org/abs/2601.22269) — port (~1 hr)
- [ArenaRL (2601.06487)](https://arxiv.org/abs/2601.06487) — port (~3 hr)
- [JudgeFlow (2601.07477)](https://arxiv.org/abs/2601.07477) — port (~2 hr, PDF in ~/Downloads)
- [Architecture-Aware Eval Metrics (2601.19583)](https://arxiv.org/abs/2601.19583) — port (~1 hr)
- [CASTER (2601.19793)](https://arxiv.org/abs/2601.19793) — closest prior art to meta-selector; cite + differentiate

Full reading list at `docs/reading_list.md` (symlinked from the shared Hackathons folder).

