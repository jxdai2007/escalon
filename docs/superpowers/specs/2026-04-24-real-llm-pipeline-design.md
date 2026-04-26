# escalon Real LLM Pipeline — Design Spec

**Layer:** 7 (B: Real LLM Pipeline swap-in — distinct from Layer 7-A Platform scaffolding)
**Status:** APPROVED (post-brainstorm, 2026-04-24)
**Related:**
- Layer 2 autoresearch loop (shipped — `2026-04-24-autoresearch-loop-design.md`)
- Layer 6 dashboard UI (shipped — `2026-04-24-dashboard-ui-design.md`)

---

## 0. Context

Layers 2 and 6 ship with a MOCK pipeline in `background.py::_run_mock_pipeline` — fake eval / diagnose / meta-select / strategy-apply functions that produce realistic-looking lineage trees without real LLM calls. This lets the UI and backend be tested end-to-end, but every "improvement" is the mock incrementing a placeholder prompt.

Layer 7-B replaces the mock with real LLM calls using the existing `integrations.py` adapters (which wrap `escalon.eval` + `escalon.introspect`). Adds cost safety, concurrency control, failure handling, and demo seed data for the 3 reference agents (humor / coder / rag).

**Locked brainstorm decisions:**

| Q | Decision |
|---|---|
| Q1 demo agents | All 3 reference agents (humor + coder + rag), staged rollout if time short |
| Q2 model routing | Mixed per-role: Haiku for high-volume eval/diagnose, Sonnet for judge+strategy, Opus for meta-selector + codegen |
| Q3 cost safety | All 4 layers: absolute env kill + wizard UX + 80% warning + per-iter cap |
| Q4 mock preservation | Keep mock behind env var `ESCALON_USE_MOCK_PIPELINE=1` for demo fallback |

**Provider constraint:** no direct Anthropic key. All Anthropic models routed through OpenRouter. Only 2 keys needed: `OPENROUTER_API_KEY` + `GEMINI_API_KEY`.

---

## 1. Architecture

### Data flow (real pipeline)

```
POST /api/loops/{id}/start
  ↓
background.py::start_in_background reads env ESCALON_USE_MOCK_PIPELINE
  ├── "1" → _run_mock_pipeline (demo fallback, existing)
  └── "0" → _run_real_pipeline (new):
       ├── check OPENROUTER_API_KEY + ESCALON_MAX_TOTAL_USD_PER_LOOP
       ├── instantiate CostMeter(max_concurrency=10) + LLMClient(cost_meter)
       ├── load AgentSpec from reference-agent catalog (or stored root version_json)
       ├── load eval_batch from data/{agent_id}_eval.json
       ├── build_real_pipeline(agent_id, cost_meter) → {eval_fn, diagnose_fn, meta_select_fn, apply_strategy_fn}
       ├── call run_loop(cfg, **pipeline, conn=conn, cost_meter=cm, loop_id=loop_id)
       └── engine runs real loop, emits real events, writes real lineage
```

### New + modified files

**New:**
- `src/escalon/loop/real_pipeline.py` — assembles real adapter fns for `run_loop`
- `scripts/download_data.py` — HuggingFace dataset seeding (3 datasets)
- `scripts/dogfood_client.py` through `scripts/dogfood_integration.py` — 10 standalone smoke-test scripts
- `data/humor_eval.json` / `data/coder_eval.json` / `data/rag_eval.json` — seeded eval batches (gitignored)
- `runs/{loop_id}.log` — per-loop JSON-lines log file (gitignored)

**Modified:**
- `src/escalon/loop/background.py` — add `_run_real_pipeline`, env-based selector
- `src/escalon/eval/client.py` — add concurrency semaphore + retry policy + CostMeter recording
- `src/escalon/api/reference_agents.py` — load `default_eval_batch` from `data/` if available
- `src/escalon/api/loops.py` — add `POST /api/loops/estimate-cost` + wire `POST /halt`
- `src/escalon/loop/config.py` — extend `HaltReason` with new literals
- `src/escalon/eval/rubric.py`, `judge_panel.py`, `tournament.py`, `diagnose.py` — bug fixes from dogfood (TBD based on actual bugs)
- `src/escalon/agents/humor_captioner.py`, `multi_agent_coder.py`, `react_rag.py` — wire to LLMClient + CostMeter
- `src/escalon/introspect/selector.py` — wire to LLMClient
- `.env.example` — add new env vars

**Unchanged:**
- Engine (`run_loop`) — pluggable fns already support real wiring
- Frontend — backend swap is transparent (same events emitted, same REST responses)
- Storage schema — same tables written
- Strategy registry — existing 5 v0 strategies already built against real LLMs in their `.apply()` implementations

---

## 2. Model Routing

### Routing table

| Role | Env var | Default |
|---|---|---|
| Agent block models | Spec'd per block in `AgentSpec` | `openrouter/anthropic/claude-haiku-4-5` |
| Rubric gen (Stage 1) | `ESCALON_MODEL_RUBRIC_GEN` | `openrouter/anthropic/claude-sonnet-4-5` |
| Rubric eval (Stage 2) | `ESCALON_MODEL_RUBRIC_EVAL` | `openrouter/anthropic/claude-haiku-4-5` |
| Diagnose (SBC + JudgeFlow) | `ESCALON_MODEL_DIAGNOSE` | `openrouter/anthropic/claude-haiku-4-5` |
| Meta-selector | `ESCALON_MODEL_SELECTOR` | `openrouter/anthropic/claude-opus-4-7` |
| Strategy apply | `ESCALON_MODEL_STRATEGY` | `openrouter/anthropic/claude-sonnet-4-5` |
| Codegen (v1) | `ESCALON_MODEL_CODEGEN` | `openrouter/anthropic/claude-opus-4-7` |
| Judge panel | `ESCALON_JUDGE_PANEL` | `openrouter/anthropic/claude-sonnet-4-5,google/gemini-2.5-flash,openrouter/openai/gpt-4.1-mini` |

### Client routing

```python
# src/escalon/eval/client.py
ROUTES = {
    "openrouter/": ("https://openrouter.ai/api/v1/", "OPENROUTER_API_KEY"),
    "google/":     ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
}
```

Model string format: `<provider>/<model_path>`. Provider prefix determines base URL + env key.

### Per-iter cost estimate

Approximate cost per iter with mixed routing:

- Agent run (N=20, haiku): ~$0.10
- Rubric eval (40 calls, haiku): ~$0.02
- Judge panel tournament (228 calls, mixed): ~$0.25
- Diagnose (SBC + JudgeFlow, mixed): ~$0.05
- Meta-selector (1 Opus call): ~$0.03
- Strategy apply (1 Sonnet call): ~$0.01
- **Total ~$0.46/iter.** Full 20-iter `standard` run: ~$9.

---

## 3. Cost Safety (4 layers)

### Layer A — Absolute kill switch

**Env:** `ESCALON_MAX_TOTAL_USD_PER_LOOP=10.0` (default)

**Enforced in:** `background.py::_run_real_pipeline` between iters. Emits `loop_paused(reason="absolute_cap")`. Independent of user config.

### Layer B — Wizard UX

**Required field:** `LoopConfig.budget.max_cost_usd` — frontend validates non-null in Step 3.

**Pre-flight estimate:** new endpoint `POST /api/loops/estimate-cost` — returns `{low, expected, high, per_iter_mean}` based on config shape. Frontend Step 3 shows: `"Estimated $2.50-$6.20 per run (expected ~$4.10). Your cap: $5.00."`

**Block start if mismatched:**
- `estimate.low > cap` → disable Start button with red blocker
- `estimate.high > cap` → yellow warning but Start allowed
- `estimate.high ≤ cap` → green, no warning

### Layer C — 80% soft warning

Engine emits `loop_paused(reason="cost_warning")` when `state.total_cost >= 0.8 × max_cost_usd`. Does NOT halt. Frontend shows yellow banner; loop continues.

### Layer D — Per-iter hard cap

```python
# In run_loop, iter loop body:
iter_start_cost = state.total_cost
# ... iter work ...
if (state.total_cost - iter_start_cost) > 2.0 * expected_per_iter_cost:
    emit("variant_build_failed", {"reason": "iter_cost_overrun"})
    state.plateau_counter += 1
    continue
```

Prevents one runaway iter from blowing the budget.

### Live $ counter (header)

Backend emits `cost_so_far` field inside every `variant_scored` event. Frontend header reads latest value. Format: `iter 7 · $3.42 / $5.00 · 2m 14s`.

---

## 4. Eval Stack Dogfood

10 smoke-test scripts, ~7-8 hr total, ~$10 budget. Each standalone + runnable. Bugs fixed inline. Order bottom-up.

1. `scripts/dogfood_client.py` — single LLM call via OpenRouter → verify auth + token tracking + cost recording (30 min)
2. `scripts/dogfood_judge_panel.py` — 3-judge pairwise on 2 dummy outputs (45 min)
3. `scripts/dogfood_tournament.py` — Seeded Single-Elim on 5 dummy outputs (30 min)
4. `scripts/dogfood_rubric_gen.py` — AdaRubric Stage 1 on sample task (45 min)
5. `scripts/dogfood_rubric_eval.py` — Stage 2 scoring of a trajectory (45 min)
6. `scripts/dogfood_diagnose_sbc.py` — 17-mode classifier on hand-crafted failing trace (45 min)
7. `scripts/dogfood_diagnose_judgeflow.py` — block-blame on 3 multi-block traces (30 min)
8. `scripts/dogfood_selector.py` — meta-selector Opus pick (30 min)
9. `scripts/dogfood_agents.py` — all 3 reference agent runners on 2 sample inputs each (1 hr)
10. `scripts/dogfood_integration.py` — full pipeline, humor agent, 2 iters, $1 cap (1 hr)

Each script ends with cost printout + assertion on output shape. Dogfood scripts committed to repo (not gitignored) for auditability.

### Expected bug areas (from code audit)

- `client.py` — OpenRouter auth header format differs slightly from OpenAI
- `rubric.py` Stage 1 — JSON parse fails on LLM-returned malformed responses; needs schema validation + retry
- `diagnose.py` — path to `vendor/sbc-replication/code/config/prompts/effect-to-cause/llm-judge-prompts.yaml` may be missing
- `judge_panel.py` — verify position-swap voting discards flipped votes correctly
- `tournament.py` — edge case at N<4

---

## 5. Real Pipeline Assembly

### `src/escalon/loop/real_pipeline.py` (NEW)

```python
def build_real_pipeline(
    agent_id: str,
    rubric_obj: Rubric | None,
    cost_meter: CostMeter,
) -> dict:
    """Return {eval_fn, diagnose_fn, meta_select_fn, apply_strategy_fn} for run_loop."""
```

Closes over `LLMClient(cost_meter)`. Lazy-caches rubric per task_description. Calls existing `escalon.eval.*` + `escalon.introspect.*` modules.

### `background.py` modifications

```python
def start_in_background(loop_id: str, db_path: str) -> bool:
    if is_running(loop_id):
        return False
    use_mock = os.environ.get("ESCALON_USE_MOCK_PIPELINE", "0") == "1"
    pipeline_fn = _run_mock_pipeline if use_mock else _run_real_pipeline
    task = asyncio.create_task(pipeline_fn(loop_id, db_path))
    _RUNNING_TASKS[loop_id] = task
    return True


async def _run_real_pipeline(loop_id: str, db_path: str) -> None:
    if not os.environ.get("OPENROUTER_API_KEY"):
        logger.warning("OPENROUTER_API_KEY missing — falling back to mock")
        await _run_mock_pipeline(loop_id, db_path)
        return
    # ... load cfg, build pipeline, call run_loop
```

### LLM client extensions

```python
# src/escalon/eval/client.py
class LLMClient:
    def __init__(self, cost_meter: CostMeter, max_concurrency: int = 10):
        self._sem = asyncio.Semaphore(max_concurrency)
        self._cost_meter = cost_meter
        self._retry_max = int(os.environ.get("ESCALON_LLM_RETRY_MAX", "3"))
        self._timeout = float(os.environ.get("ESCALON_LLM_TIMEOUT_SEC", "60"))

    async def complete(self, model: str, messages: list[dict], **kwargs) -> Response:
        async with self._sem:
            for attempt in range(self._retry_max):
                try:
                    resp = await self._raw_call(model, messages, timeout=self._timeout, **kwargs)
                    self._cost_meter.record(
                        provider=model,
                        tokens_in=resp.usage.input_tokens,
                        tokens_out=resp.usage.output_tokens,
                    )
                    return resp
                except RateLimitError:
                    if attempt == self._retry_max - 1:
                        raise
                    await asyncio.sleep(2 ** attempt)
```

---

## 6. Concurrency + Retries

- Global semaphore in `LLMClient`: default 10 concurrent calls. Env: `ESCALON_LLM_CONCURRENCY`.
- Exponential backoff on 429/503: 1s → 2s → 4s. Max 3 retries. Env: `ESCALON_LLM_RETRY_MAX`.
- Timeout 60s per call, 1 retry. Env: `ESCALON_LLM_TIMEOUT_SEC`.
- Judge panel internal parallelism: within a pair's 6 calls (3 judges × 2 orderings), fire concurrently. Sequential across pairs (sem controls fan-out).
- Rubric Stage 1 cached per `task_description` (in `build_real_pipeline._rubric_cache`).

---

## 7. Failure Handling

New `HaltReason` literals (add to `config.py`):

```python
HaltReason = Literal[
    # existing...
    "absolute_cap",
    "missing_api_key",
    "network_error",
]
```

Frontend halt-reason → banner color/CTA mapping:

| Reason | Color | CTA |
|---|---|---|
| `budget_*` (iter/cost/wall) | Green | "Continue with +N" |
| `plateau` | Yellow | "Expand library / add examples" |
| `absolute_cap` | Red | "Raise ESCALON_MAX_TOTAL_USD_PER_LOOP" |
| `missing_api_key` | Red | "Set OPENROUTER_API_KEY + restart" |
| `agent_broken` | Orange | "View failing traces" |
| `network_error` | Orange | "Retry" |
| `evaluator_unreliable` | Orange | "Re-seed rubric" |

Agent runtime errors (>30% of batch): `trace.meta["error"]` set, score=0. Signal engine via `agent_broken_signal` → halt.

Logging: per-loop JSON-lines file at `runs/{loop_id}.log`. Dashboard links to file path on node detail panel.

---

## 8. Demo Seed Data

3 datasets downloaded via `scripts/download_data.py`:

| Agent | Dataset | HF name | Subset | Size |
|---|---|---|---|---|
| humor | New Yorker Caption Contest | `yguooo/newyorker_caption_ranking` | dev sample | 20 |
| coder | HumanEval | `openai_humaneval` | HumanEval/0..19 | 20 |
| rag | HotpotQA (distractor) | `hotpot_qa` | dev sample | 20 |

Stored at `data/{agent_id}_eval.json` (gitignored). Reference-agent endpoint (`GET /api/reference-agents`) loads from these files at boot with fallback to hardcoded 3-item defaults.

### Pre-demo checklist

- [ ] `scripts/download_data.py` run successfully → 3 JSON files in `data/`
- [ ] Each agent's dogfood integration script passed (`dogfood_integration.py --agent humor`, etc.)
- [ ] Pre-recorded 3 `deep` runs as demo fallback videos
- [ ] `.env` has valid keys
- [ ] `ESCALON_MAX_TOTAL_USD_PER_LOOP=3.0` for live
- [ ] `ESCALON_USE_MOCK_PIPELINE=1` tested as fallback

---

## 9. Storage Schema Updates

No new tables. New OPTIONAL columns:

```sql
-- loops table additions
ALTER TABLE loops ADD COLUMN eval_batch_json TEXT;     -- for per-loop custom batches
ALTER TABLE loops ADD COLUMN cost_ceiling REAL;        -- snapshotted max_cost_usd at start
```

Or: store these in existing `budget_json` blob. v0 decision: snapshot cost_ceiling in `budget_json`. Skip schema migration.

---

## 10. API Surface Additions

```
POST /api/loops/estimate-cost           → cost estimate for wizard step 3
POST /api/loops/{loop_id}/halt          → wire existing endpoint to kill background task
```

Both are MUST-SHIP. Halt was Layer 2 stretch — promoted here.

---

## 11. Risks + Mitigations

| Risk | P | Impact | Mitigation |
|---|---|---|---|
| OpenRouter 429 cascades | HIGH | Loop crashes | Semaphore + retry + backoff (§6) |
| Dogfood surfaces major bug in rubric.py | MED | 4+ hr delay | Fall back to hand-written rubrics (DESIGN.md Appendix D) |
| Judge panel tie-storms waste $ | MED | Runs abort early | Skip eval iter + emit `evaluator_degraded` (§7) |
| Cost overrun on a single run | LOW | $50+ loss | 4-layer safety (§3) catches at multiple levels |
| Demo stage API down | MED | No live demo | Mock fallback via env flag + pre-recorded videos |
| Dataset download flaky (HF rate-limited) | LOW | Datasets empty | Fallback hardcoded 3-item defaults |
| Reference agent runners never tested end-to-end | MED | Live demo bug | Dogfood step 9 before integration |
| Opus meta-selector returns garbage / invalid JSON | MED | Bad picks | Structured output via `response_format` + hard-coded archetype fallbacks (from DESIGN.md Appendix A) |

---

## 12. Scope Cuts

Explicitly NOT in this layer:

- Platform auth / multi-user (Layer 7-A)
- Deploy config (Fly/Render/Vercel) (Layer 7-A)
- Continuous mode background worker hardening (Layer 2 stretch / Layer 7-A)
- Directive endpoint wiring (Layer 2 stretch)
- Pause/resume endpoints wiring (Layer 2 stretch) — only halt promoted to MUST
- Codegen strategy implementation (Layer 4)
- Failure corpus cross-loop learning (Layer 2 stretch)
- Layer 5 chat-based intake wizard
- Real-time browser cost streaming animations beyond per-iter tick

---

## 13. Open Questions

1. **AdaRubric Stage 1 determinism** — if prompt returns non-JSON on first try, retry with `response_format={"type":"json_object"}` on OpenRouter? Gemini doesn't support this flag. Handle divergently.
2. **HuggingFace dataset API key** — some datasets are gated; `datasets.load_dataset` may need `HF_TOKEN`. Add to `.env.example` if needed after dogfood step 9.
3. **Reference agent block prompts** — currently stubs. Dogfood step 9 determines if each needs real prompt engineering. Budget 30 min per agent for prompt tuning.
4. **Cost ceiling for demo `quick` preset** — $1 realistic for humor (1 block × 5 iters). Coder/rag at $1 may halt prematurely. Consider `quick-cheap` ($1) vs `quick-coder` ($3) presets.
5. **Should rubric be user-visible in wizard Step 3 review?** — AdaRubric auto-generates the criteria. Shows trust. But adds API call before user confirms. v0 decision: show only if cached (no extra call).
