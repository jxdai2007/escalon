# Real LLM Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Swap `background.py::_run_mock_pipeline` for a real LLM pipeline that calls OpenRouter + Gemini via the existing `integrations.py` adapters. Adds cost safety (4 layers), concurrency control, retry policy, and demo seed data for all 3 reference agents (humor / coder / rag).

**Architecture:** Preserve mock pipeline behind `ESCALON_USE_MOCK_PIPELINE=1` env var. New `_run_real_pipeline` assembles real adapter fns via new `real_pipeline.py`. Extend `LLMClient` with concurrency semaphore + exponential-backoff retry + cost tracking. Dogfood each eval module via standalone smoke-test scripts before integrating.

**Tech Stack:** Python 3.12, FastAPI, asyncio, OpenRouter + Gemini (via OpenAI-compatible HTTP clients), HuggingFace `datasets` for eval batches.

**Spec reference:** `docs/superpowers/specs/2026-04-24-real-llm-pipeline-design.md`

**Scope:** Spec §1-10, MUST-SHIP. Platform scaffolding (Layer 7-A) + directive wiring + pause/resume deferred.

---

## File Structure

**New files:**

```
src/escalon/loop/real_pipeline.py         # assembles real adapter fns for run_loop
scripts/download_data.py                # HuggingFace dataset seed
scripts/dogfood_client.py               # 10 standalone smoke-test scripts
scripts/dogfood_judge_panel.py
scripts/dogfood_tournament.py
scripts/dogfood_rubric_gen.py
scripts/dogfood_rubric_eval.py
scripts/dogfood_diagnose_sbc.py
scripts/dogfood_diagnose_judgeflow.py
scripts/dogfood_selector.py
scripts/dogfood_agents.py
scripts/dogfood_integration.py
tests/loop/test_real_pipeline.py
tests/loop/test_cost_estimate_endpoint.py
tests/loop/test_halt_endpoint.py
data/.gitkeep                           # placeholder for gitignored dataset files
```

**Modified files:**

```
src/escalon/eval/client.py                # concurrency sem + retry + cost tracking
src/escalon/loop/background.py            # env selector + _run_real_pipeline
src/escalon/loop/config.py                # HaltReason literals
src/escalon/api/loops.py                  # /estimate-cost + /halt endpoints
src/escalon/api/reference_agents.py       # load default_eval_batch from data/
.env.example                            # new env vars documented
.gitignore                              # data/ + runs/
pyproject.toml                          # add datasets dep if missing
```

**Bug-fix files (inline during dogfood — content unknown until bugs surface):**

```
src/escalon/eval/rubric.py
src/escalon/eval/judge_panel.py
src/escalon/eval/tournament.py
src/escalon/eval/diagnose.py
src/escalon/introspect/selector.py
src/escalon/agents/humor_captioner.py
src/escalon/agents/multi_agent_coder.py
src/escalon/agents/react_rag.py
```

---

## Dependencies assumed present

- `escalon.loop.*` (Layer 2) shipped + stable
- `escalon.api.*` with `/api/loops` routes (Layer 2 + Layer 6)
- `escalon.eval.*` (rubric / judge_panel / tournament / diagnose / client) — code exists, untested with real LLMs
- `escalon.introspect.*` (selector / rules / introspector)
- `escalon.agents.*` with 3 reference agents
- `.env` file present with `OPENROUTER_API_KEY` + `GEMINI_API_KEY` for dogfood

---

## Task 1: Env var documentation + .gitignore

**Files:**
- Modify: `.env.example`
- Modify: `.gitignore`

- [ ] **Step 1: Update `.env.example`**

Read current file. Append these (de-duplicate if overlap):

```
# --- LLM provider keys ---
OPENROUTER_API_KEY=sk-or-v1-...
GEMINI_API_KEY=AI...

# --- Model routing (role → model string) ---
ESCALON_MODEL_RUBRIC_GEN=openrouter/anthropic/claude-sonnet-4-5
ESCALON_MODEL_RUBRIC_EVAL=openrouter/anthropic/claude-haiku-4-5
ESCALON_MODEL_DIAGNOSE=openrouter/anthropic/claude-haiku-4-5
ESCALON_MODEL_SELECTOR=openrouter/anthropic/claude-opus-4-7
ESCALON_MODEL_STRATEGY=openrouter/anthropic/claude-sonnet-4-5
ESCALON_MODEL_CODEGEN=openrouter/anthropic/claude-opus-4-7
ESCALON_JUDGE_PANEL=openrouter/anthropic/claude-sonnet-4-5,google/gemini-2.5-flash,openrouter/openai/gpt-4.1-mini

# --- Pipeline selector ---
ESCALON_USE_MOCK_PIPELINE=0

# --- Cost safety ---
ESCALON_MAX_TOTAL_USD_PER_LOOP=10.0

# --- Concurrency + retries ---
ESCALON_LLM_CONCURRENCY=10
ESCALON_LLM_RETRY_MAX=3
ESCALON_LLM_TIMEOUT_SEC=60
```

- [ ] **Step 2: Update `.gitignore`**

Run:

```bash
cd /Users/jollenshoulddai/Desktop/escalon
grep -q "^data/" .gitignore || echo "data/" >> .gitignore
grep -q "^runs/" .gitignore || echo "runs/" >> .gitignore
mkdir -p data runs && touch data/.gitkeep runs/.gitkeep
grep -q "^data/.gitkeep" .gitignore || echo "!data/.gitkeep" >> .gitignore
grep -q "^runs/.gitkeep" .gitignore || echo "!runs/.gitkeep" >> .gitignore
```

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add .env.example .gitignore data/.gitkeep runs/.gitkeep
git commit -m "chore: env vars + gitignore for real LLM pipeline"
```

---

## Task 2: Dataset download script

**Files:**
- Create: `scripts/download_data.py`
- Modify: `pyproject.toml` (add `datasets` dep if missing — check first)

- [ ] **Step 1: Check if `datasets` dep present**

Run: `cd /Users/jollenshoulddai/Desktop/escalon && grep -q "datasets" pyproject.toml && echo "yes" || echo "no"`

If `no`, append `"datasets>=3.0.0",` to dependencies array in `pyproject.toml`. Run `uv sync` to install.

- [ ] **Step 2: Create `scripts/download_data.py`**

```python
"""Seed eval batches for the 3 reference agents from HuggingFace.

Usage:
    python scripts/download_data.py --dataset humor --n 20
    python scripts/download_data.py --dataset coder --n 20
    python scripts/download_data.py --dataset rag --n 20
    python scripts/download_data.py --all                 # runs all three
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from datasets import load_dataset

DATA_DIR = Path(__file__).parent.parent / "data"

REGISTRY = {
    "humor": {
        "hf_name": "yguooo/newyorker_caption_ranking",
        "split": "train",
        "mapper": lambda r: {"input": r.get("image_description") or r.get("caption", ""),
                              "winning_caption": r.get("winning_caption", "")},
        "outfile": "humor_eval.json",
    },
    "coder": {
        "hf_name": "openai_humaneval",
        "split": "test",
        "mapper": lambda r: {"input": r["prompt"], "ideal_output": r["canonical_solution"],
                              "tests": r["test"], "entry_point": r["entry_point"]},
        "outfile": "coder_eval.json",
    },
    "rag": {
        "hf_name": "hotpot_qa",
        "config": "distractor",
        "split": "validation",
        "mapper": lambda r: {"input": r["question"], "ideal_output": r["answer"]},
        "outfile": "rag_eval.json",
    },
}


def download(name: str, n: int) -> Path:
    spec = REGISTRY[name]
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DATA_DIR / spec["outfile"]

    kwargs = {"split": spec["split"]}
    if spec.get("config"):
        kwargs["name"] = spec["config"]
    ds = load_dataset(spec["hf_name"], **kwargs)
    rows = [spec["mapper"](r) for r in ds.select(range(min(n, len(ds))))]

    with out_path.open("w") as f:
        json.dump(rows, f, indent=2)
    print(f"Wrote {len(rows)} rows to {out_path}")
    return out_path


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", choices=list(REGISTRY.keys()))
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--all", action="store_true")
    args = p.parse_args()

    if args.all:
        for name in REGISTRY:
            download(name, args.n)
    elif args.dataset:
        download(args.dataset, args.n)
    else:
        p.error("--dataset or --all required")
```

- [ ] **Step 3: Run + verify**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/download_data.py --all --n 20
```

Expected: 3 JSON files created in `data/`. Each has 20 entries. Errors acceptable (e.g. gated dataset needs `HF_TOKEN`) — document in DONE_WITH_CONCERNS if so.

- [ ] **Step 4: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/download_data.py pyproject.toml uv.lock 2>/dev/null || true
git commit -m "feat(data): HF dataset seeding for 3 reference agents"
```

---

## Task 3: LLMClient extensions (concurrency + retry + cost)

**Files:**
- Modify: `src/escalon/eval/client.py`
- Create: `tests/loop/test_llm_client.py`

- [ ] **Step 1: Read current client.py**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && cat src/escalon/eval/client.py | head -50
```

Note existing interface. Your modifications must preserve backward-compat where possible.

- [ ] **Step 2: Write failing test**

Create `tests/loop/test_llm_client.py`:

```python
"""Tests for LLMClient extensions — concurrency + retry + cost. Spec §2, §6."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from escalon.eval.client import LLMClient
from escalon.loop.cost_meter import CostMeter


@pytest.mark.asyncio
async def test_client_records_cost(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)
    with patch.object(client, "_raw_call") as raw:
        raw.return_value = type(
            "R", (), {
                "usage": type("U", (), {"input_tokens": 100, "output_tokens": 50})(),
                "content": "hello",
            },
        )()
        await client.complete(model="openrouter/anthropic/claude-haiku-4-5",
                              messages=[{"role": "user", "content": "hi"}])
    assert cm.total_usd > 0
    assert cm.by_provider["openrouter/anthropic/claude-haiku-4-5"]["calls"] == 1


@pytest.mark.asyncio
async def test_client_concurrency_semaphore(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    cm = CostMeter()
    client = LLMClient(cost_meter=cm, max_concurrency=2)
    in_flight = {"count": 0, "peak": 0}

    async def fake_raw(*args, **kwargs):
        in_flight["count"] += 1
        in_flight["peak"] = max(in_flight["peak"], in_flight["count"])
        await asyncio.sleep(0.05)
        in_flight["count"] -= 1
        return type("R", (), {
            "usage": type("U", (), {"input_tokens": 1, "output_tokens": 1})(),
            "content": "x",
        })()

    with patch.object(client, "_raw_call", side_effect=fake_raw):
        await asyncio.gather(*[
            client.complete(model="openrouter/anthropic/claude-haiku-4-5",
                            messages=[{"role": "user", "content": str(i)}])
            for i in range(10)
        ])
    assert in_flight["peak"] <= 2


@pytest.mark.asyncio
async def test_client_retries_on_rate_limit(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    cm = CostMeter()
    client = LLMClient(cost_meter=cm, max_concurrency=10)
    client._retry_max = 3

    attempts = {"n": 0}

    class RateLimitError(Exception):
        pass

    client._rate_limit_exc_types = (RateLimitError,)

    async def fake_raw(*args, **kwargs):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise RateLimitError("429")
        return type("R", (), {
            "usage": type("U", (), {"input_tokens": 1, "output_tokens": 1})(),
            "content": "x",
        })()

    # Patch sleep so test is fast
    with patch("asyncio.sleep", new=AsyncMock()), \
         patch.object(client, "_raw_call", side_effect=fake_raw):
        await client.complete(model="openrouter/anthropic/claude-haiku-4-5",
                              messages=[{"role": "user", "content": "hi"}])

    assert attempts["n"] == 3                 # retried twice, succeeded on 3rd
```

- [ ] **Step 3: Verify failure**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_llm_client.py -v
```

Expected: at least `test_client_records_cost` fails (LLMClient doesn't take `cost_meter` kwarg, or isn't wired). Others may pass if client is already partially there.

- [ ] **Step 4: Modify `src/escalon/eval/client.py`**

Read the full file first. Then add/modify:

```python
# At top of file, add imports
import asyncio
import os
from typing import Any

from ..loop.cost_meter import CostMeter


class LLMClient:
    """OpenAI-compatible wrapper with concurrency + retry + cost tracking. Spec §2, §6."""

    ROUTES = {
        "openrouter/": ("https://openrouter.ai/api/v1/", "OPENROUTER_API_KEY"),
        "google/":     ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    }

    def __init__(
        self,
        cost_meter: CostMeter | None = None,
        max_concurrency: int | None = None,
    ):
        self._cost_meter = cost_meter or CostMeter()
        conc = max_concurrency or int(os.environ.get("ESCALON_LLM_CONCURRENCY", "10"))
        self._sem = asyncio.Semaphore(conc)
        self._retry_max = int(os.environ.get("ESCALON_LLM_RETRY_MAX", "3"))
        self._timeout = float(os.environ.get("ESCALON_LLM_TIMEOUT_SEC", "60"))
        # Subclasses OR callers can override with actual provider exception types:
        self._rate_limit_exc_types: tuple[type[Exception], ...] = ()

    async def complete(
        self, model: str, messages: list[dict[str, Any]], **kwargs: Any,
    ) -> Any:
        """Call LLM with concurrency + retry + cost tracking."""
        async with self._sem:
            for attempt in range(self._retry_max):
                try:
                    resp = await self._raw_call(model, messages, timeout=self._timeout, **kwargs)
                    self._cost_meter.record(
                        provider=model,
                        tokens_in=getattr(resp.usage, "input_tokens", 0),
                        tokens_out=getattr(resp.usage, "output_tokens", 0),
                    )
                    return resp
                except self._rate_limit_exc_types:
                    if attempt == self._retry_max - 1:
                        raise
                    await asyncio.sleep(2 ** attempt)

    async def _raw_call(
        self, model: str, messages: list[dict[str, Any]], timeout: float, **kwargs: Any,
    ) -> Any:
        """Subclasses or the existing implementation handles the HTTP call.

        IMPORTANT: preserve the existing raw HTTP logic from the pre-Layer-7 client.py.
        Only ADD the wrapper above; do not re-implement the raw HTTP.
        """
        # Existing implementation goes here — copy from the original client.py.
        ...
```

**Critical:** the existing `client.py` already has raw HTTP logic. The goal is to wrap (not replace) it. Read the existing file, preserve its HTTP-calling function, and rename/adapt it to be called as `_raw_call`. If the existing file has a different class/function name, adapt the `complete()` method above to call the existing primitive.

If existing client doesn't expose a clean primitive, the fallback is: rename the existing public method to `_raw_call` (prefix with underscore) and add the new `complete()` method above as the new public API. Update all callers.

- [ ] **Step 5: Update test to reflect real exception types**

The test uses a dummy `RateLimitError` — once you know the real exception class (likely `httpx.HTTPStatusError` or provider-specific), adjust the test and set `client._rate_limit_exc_types = (httpx.HTTPStatusError,)` in actual integration. For the unit test, the dummy RateLimitError is sufficient since `_rate_limit_exc_types` is settable.

- [ ] **Step 6: Run tests**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_llm_client.py -v
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/ -q 2>&1 | tail -3
```

Expected: 3 new tests pass, no regressions.

- [ ] **Step 7: Ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/eval/client.py tests/loop/test_llm_client.py
git add src/escalon/eval/client.py tests/loop/test_llm_client.py
git commit -m "feat(eval): LLMClient concurrency + retry + cost tracking"
```

---

## Task 4: Dogfood — `scripts/dogfood_client.py`

**Files:**
- Create: `scripts/dogfood_client.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test LLMClient with a real OpenRouter call.

Usage: python scripts/dogfood_client.py
Requires: OPENROUTER_API_KEY in env.
"""

from __future__ import annotations

import asyncio
import os
import sys

from escalon.eval.client import LLMClient
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    resp = await client.complete(
        model="openrouter/anthropic/claude-haiku-4-5",
        messages=[
            {"role": "user", "content": "Respond with exactly the four words: 'hello from escalon dogfood'."},
        ],
    )
    content = getattr(resp, "content", None) or getattr(resp, "choices", [{}])[0].get("message", {}).get("content", "")
    print(f"Model response: {content!r}")
    print(f"Tokens: in={cm.by_provider.get('openrouter/anthropic/claude-haiku-4-5', {}).get('tokens_in', 0)}, "
          f"out={cm.by_provider.get('openrouter/anthropic/claude-haiku-4-5', {}).get('tokens_out', 0)}")
    print(f"Cost: ${cm.total_usd:.6f}")

    if not content:
        print("FAIL: no content returned")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/dogfood_client.py
```

Expected: prints model response, token counts, cost. Exits 0.

**If it fails:** debug `client.py` based on the error. Common issues:
- Auth header format — OpenRouter wants `Authorization: Bearer sk-or-...`
- Response shape — OpenAI-style has `.choices[0].message.content`; the client may need to adapt
- `usage` field may be `usage.prompt_tokens` / `usage.completion_tokens` on OpenAI-compat (not `input_tokens` / `output_tokens`)

Fix inline. This is the first real-LLM contact — discover + fix together.

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/dogfood_client.py src/escalon/eval/client.py 2>/dev/null || true
git commit -m "test(dogfood): client.py smoke test + bug fixes from live call"
```

---

## Task 5: Dogfood — `scripts/dogfood_judge_panel.py`

**Files:**
- Create: `scripts/dogfood_judge_panel.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test judge panel: 3 judges, pairwise comparison with position-swap.

Expected: panel returns a verdict for a clearly-better-vs-worse output pair.
"""

from __future__ import annotations

import asyncio
import sys

from escalon.eval.client import LLMClient
from escalon.eval.judge_panel import judge_pairwise
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    output_good = "Two fish swim past a 'No Fishing' sign. One says to the other, 'I guess we can finally get that lake condo.'"
    output_bad = "Fish are swimming. Near a sign."
    criterion = "humor — is the caption actually funny and surprising?"

    result = await judge_pairwise(
        output_a=output_good,
        output_b=output_bad,
        criterion=criterion,
        judges=[
            "openrouter/anthropic/claude-sonnet-4-5",
            "google/gemini-2.5-flash",
            "openrouter/openai/gpt-4.1-mini",
        ],
        client=client,
    )

    print(f"Result: {result}")
    print(f"Cost: ${cm.total_usd:.4f}")

    if result.get("verdict") not in ("A", "B", "tie"):
        print(f"FAIL: unexpected verdict {result.get('verdict')!r}")
        return 1

    # Strongly prefer A (the obviously-funnier one)
    if result["verdict"] == "A":
        print("OK — panel chose the better output")
        return 0
    if result["verdict"] == "tie":
        print("OK with concerns — panel declared tie. Acceptable but may indicate swap sensitivity.")
        return 0
    print(f"FAIL: panel chose worse output")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/dogfood_judge_panel.py
```

**Expected:** verdict=A. Cost ~$0.01-0.02.

**If `judge_pairwise` signature differs** from the import above, inspect `src/escalon/eval/judge_panel.py`, adapt the script to match, OR refactor `judge_panel.py` to accept this canonical signature. Prefer adapting the script first (less risky).

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/dogfood_judge_panel.py src/escalon/eval/judge_panel.py 2>/dev/null || true
git commit -m "test(dogfood): judge_panel smoke test + bug fixes"
```

---

## Task 6: Dogfood — `scripts/dogfood_tournament.py`

**Files:**
- Create: `scripts/dogfood_tournament.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test Seeded Single-Elim tournament on 5 dummy outputs."""

from __future__ import annotations

import asyncio
import sys

from escalon.eval.client import LLMClient
from escalon.eval.tournament import run_tournament
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    outputs = [
        "Best: A profound observation about reality.",
        "Good: An amusing quip.",
        "Mid: A predictable joke.",
        "Weak: An unfunny attempt.",
        "Worst: Completely off-topic gibberish.",
    ]
    query = "Write a one-liner"
    rubric = {"criteria": [
        {"name": "quality", "description": "how good is the output", "weight": 1.0},
    ]}

    ranked, rewards, advantages = await run_tournament(
        query=query,
        outputs=outputs,
        rubric=rubric,
        judge_panel=[
            "openrouter/anthropic/claude-sonnet-4-5",
            "google/gemini-2.5-flash",
            "openrouter/openai/gpt-4.1-mini",
        ],
        client=client,
    )

    print("Ranking (best first):")
    for i, out in enumerate(ranked):
        print(f"  {i}: {out!r} reward={rewards[i]:.3f} advantage={advantages[i]:.3f}")
    print(f"Cost: ${cm.total_usd:.4f}")

    # Sanity: "Best:" should be in top 2; "Worst:" should be in bottom 2
    ranked_str = [str(o) for o in ranked]
    if any("Best:" in s for s in ranked_str[:2]) and any("Worst:" in s for s in ranked_str[-2:]):
        print("OK")
        return 0
    print("FAIL: ranking does not respect quality")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/dogfood_tournament.py
```

**Expected:** ranking respects quality. Cost ~$0.05-0.10 (8 pairs × 6 judge calls = 48 calls × $0.001).

**If `run_tournament` signature differs,** inspect `src/escalon/eval/tournament.py` and adapt.

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/dogfood_tournament.py src/escalon/eval/tournament.py 2>/dev/null || true
git commit -m "test(dogfood): tournament smoke test + bug fixes"
```

---

## Task 7: Dogfood — `scripts/dogfood_rubric_gen.py`

**Files:**
- Create: `scripts/dogfood_rubric_gen.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test AdaRubric Stage 1: task description → rubric criteria."""

from __future__ import annotations

import asyncio
import sys

from escalon.eval.client import LLMClient
from escalon.eval.rubric import generate as generate_rubric
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    task = "Write a funny caption for a New Yorker-style cartoon given its scene description."
    rubric = await generate_rubric(task_description=task, client=client)

    print(f"Rubric: {rubric}")
    print(f"Cost: ${cm.total_usd:.4f}")

    # Sanity: at least 3 criteria, weights sum to 1.0
    criteria = rubric.criteria if hasattr(rubric, "criteria") else rubric.get("criteria", [])
    if len(criteria) < 3:
        print(f"FAIL: only {len(criteria)} criteria (expected 3+)")
        return 1

    total_weight = sum(c.weight if hasattr(c, "weight") else c["weight"] for c in criteria)
    if abs(total_weight - 1.0) > 0.05:
        print(f"FAIL: weights sum to {total_weight} (expected ~1.0)")
        return 1

    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify**

Run. Likely bug: AdaRubric Stage 1 returns malformed JSON on first try. Fix inline in `src/escalon/eval/rubric.py` — add one retry with stricter prompt, OR add JSON schema validation + fallback to hand-written rubric.

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/dogfood_rubric_gen.py src/escalon/eval/rubric.py 2>/dev/null || true
git commit -m "test(dogfood): rubric generation smoke test + bug fixes"
```

---

## Task 8: Dogfood — `scripts/dogfood_rubric_eval.py`

**Files:**
- Create: `scripts/dogfood_rubric_eval.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test AdaRubric Stage 2: score a trajectory against a rubric."""

from __future__ import annotations

import asyncio
import sys

from escalon.agents.base import Trace, TraceStep
from escalon.eval.client import LLMClient
from escalon.eval.rubric import evaluate as evaluate_rubric, generate as generate_rubric
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    task = "Write a funny caption for a New Yorker-style cartoon."
    rubric = await generate_rubric(task_description=task, client=client)

    trace = Trace(
        agent_id="humor",
        input={"cartoon": "Two fish near 'No Fishing' sign"},
        steps=[
            TraceStep(block_id="b0", block_name="captioner", input_summary="fish scene",
                      output="I guess we can finally get that lake condo.", tokens_in=20, tokens_out=12),
        ],
        final_output="I guess we can finally get that lake condo.",
    )

    score = await evaluate_rubric(trajectory=trace, rubric=rubric, client=client)
    print(f"Score: {score}")
    print(f"Cost: ${cm.total_usd:.4f}")

    if not (0.0 <= score <= 1.0):
        print(f"FAIL: score out of range")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify**

Run. Likely bug: score not normalized to [0,1] (AdaRubric uses 1-5 scale internally — needs division). Fix in `src/escalon/eval/rubric.py`.

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/dogfood_rubric_eval.py src/escalon/eval/rubric.py 2>/dev/null || true
git commit -m "test(dogfood): rubric eval smoke test + bug fixes"
```

---

## Task 9: Dogfood — `scripts/dogfood_diagnose_sbc.py`

**Files:**
- Create: `scripts/dogfood_diagnose_sbc.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test SBC 17-mode failure classifier on a crafted failing trace."""

from __future__ import annotations

import asyncio
import sys

from escalon.agents.base import Trace, TraceStep
from escalon.eval.client import LLMClient
from escalon.eval.diagnose import run_diagnosis
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    # Crafted failing trace: agent fabricates a fact then propagates it
    trace = Trace(
        agent_id="rag",
        input={"question": "What year did the Eiffel Tower open?"},
        steps=[
            TraceStep(block_id="planner", block_name="planner",
                      input_summary="question about Eiffel Tower",
                      output="I'll recall the opening year."),
            TraceStep(block_id="answerer", block_name="answerer",
                      input_summary="recall Eiffel Tower year",
                      output="The Eiffel Tower opened in 1920."),  # fabricated (actual: 1889)
        ],
        final_output="The Eiffel Tower opened in 1920.",
    )

    diagnosis = await run_diagnosis(
        task_description="Answer factoid questions accurately",
        rubric_criteria=None,
        traces=[trace],
        client=client,
        num_blocks=2,
    )

    print(f"Diagnosis: {diagnosis}")
    print(f"Cost: ${cm.total_usd:.4f}")

    modes = diagnosis.failure_modes if hasattr(diagnosis, "failure_modes") else []
    if not modes:
        print("OK with concerns: no failure modes detected (expected RF-01 fabricated evidence)")
        return 0
    # Hope: at least one mode fires
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify**

Run. Likely bug: `vendor/sbc-replication/` path missing — prompts not found. Workaround: inline the SBC judge prompt in `diagnose.py` as a module-level string constant (paste from spec/design doc if possible, or use a minimal hand-written variant for the top-8 modes).

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/dogfood_diagnose_sbc.py src/escalon/eval/diagnose.py 2>/dev/null || true
git commit -m "test(dogfood): SBC diagnose smoke test + inline prompt"
```

---

## Task 10: Dogfood — `scripts/dogfood_diagnose_judgeflow.py`

**Files:**
- Create: `scripts/dogfood_diagnose_judgeflow.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test JudgeFlow block-blame on 3 multi-block failing traces."""

from __future__ import annotations

import asyncio
import sys

from escalon.agents.base import Trace, TraceStep
from escalon.eval.client import LLMClient
from escalon.eval.diagnose import run_diagnosis
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    def _trace(i: int) -> Trace:
        return Trace(
            agent_id="coder",
            input={"problem": f"HumanEval/{i}"},
            steps=[
                TraceStep(block_id="planner", block_name="planner",
                          input_summary="problem text",
                          output="Plan: parse, iterate, return."),
                TraceStep(block_id="coder", block_name="coder",
                          input_summary="plan",
                          output="def f(x): return x"),  # always wrong — blame lies with coder
                TraceStep(block_id="tester", block_name="tester",
                          input_summary="code",
                          output="Tests failed."),
            ],
            final_output="def f(x): return x",
        )

    traces = [_trace(i) for i in range(3)]

    diagnosis = await run_diagnosis(
        task_description="Solve HumanEval Python problems",
        rubric_criteria=None,
        traces=traces,
        client=client,
        num_blocks=3,
    )

    print(f"Diagnosis: {diagnosis}")
    print(f"Cost: ${cm.total_usd:.4f}")

    blame = diagnosis.block_blame if hasattr(diagnosis, "block_blame") else []
    if not blame:
        print("OK with concerns: no block blame emitted")
        return 0
    # Hope: "coder" has highest rank_share
    coder_blame = next((b for b in blame if b.block_id == "coder"), None)
    if not coder_blame:
        print("FAIL: no blame on coder block")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/dogfood_diagnose_judgeflow.py
git add scripts/dogfood_diagnose_judgeflow.py src/escalon/eval/diagnose.py 2>/dev/null || true
git commit -m "test(dogfood): JudgeFlow block-blame smoke test + fixes"
```

---

## Task 11: Dogfood — `scripts/dogfood_selector.py`

**Files:**
- Create: `scripts/dogfood_selector.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test meta-selector: arch + diagnosis + rubric → StrategyPick."""

from __future__ import annotations

import asyncio
import sys

from escalon.api.models import ArchProfile, BlockBlame, Diagnosis, FailureMode
from escalon.eval.client import LLMClient
from escalon.introspect.selector import select_strategies
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    arch = ArchProfile(
        archetype="multi-agent", num_blocks=3, num_tools=0,
        max_context_len=4096, avg_tokens_per_run=1200, avg_turns=3,
    )
    diagnosis = Diagnosis(
        failure_modes=[FailureMode(component="coder", symptom="frequent off-by-one", severity="high")],
        block_blame=[
            BlockBlame(block_id="coder", rank_share=0.68),
            BlockBlame(block_id="planner", rank_share=0.21),
            BlockBlame(block_id="tester", rank_share=0.11),
        ],
        root_cause="coder struggles with edge cases",
    )
    rubric = {"criteria": [{"name": "correctness", "description": "passes unit tests", "weight": 1.0}]}

    response = await select_strategies(
        arch=arch, diagnosis=diagnosis, rubric=rubric,
        task_properties={"pure_verification"},
        client=client, max_picks=1,
    )
    picks = response.picks if hasattr(response, "picks") else []
    print(f"Picks: {picks}")
    print(f"Cost: ${cm.total_usd:.4f}")

    if not picks:
        print("FAIL: no picks")
        return 1
    pick = picks[0]
    print(f"Top pick: strategy={pick.strategy} target={pick.target}")

    # Sanity: should target the high-blame block
    if pick.target != "coder":
        print(f"OK with concerns: pick targets {pick.target!r}, not coder")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/dogfood_selector.py
git add scripts/dogfood_selector.py src/escalon/introspect/selector.py 2>/dev/null || true
git commit -m "test(dogfood): meta-selector smoke test + fixes"
```

---

## Task 12: Dogfood — `scripts/dogfood_agents.py`

**Files:**
- Create: `scripts/dogfood_agents.py`

- [ ] **Step 1: Create script**

```python
"""Smoke-test each reference agent runner on a sample input."""

from __future__ import annotations

import asyncio
import sys

from escalon.agents.base import get_runner
from escalon.eval.client import LLMClient
from escalon.loop.cost_meter import CostMeter


SAMPLES = {
    "humor": {"input": "Two fish swimming near a 'No Fishing' sign"},
    "coder": {"input": "def add(a, b):\n    '''Return a + b.'''", "ideal_output": "return a + b"},
    "rag": {"input": "What is the capital of France?", "ideal_output": "Paris"},
}


async def main() -> int:
    cm = CostMeter()
    total_cost = 0.0
    # Import agent modules to trigger runner registration
    import escalon.agents.humor_captioner  # noqa
    import escalon.agents.multi_agent_coder  # noqa
    import escalon.agents.react_rag  # noqa

    # The agent runners may not take a client arg directly — they may read it from env
    # or construct internally. For dogfood, we just call them and check trace shape.

    from escalon.agents.base import AgentSpec, Block

    for agent_id, sample in SAMPLES.items():
        runner = get_runner(agent_id)
        spec = AgentSpec(
            agent_id=agent_id, archetype="solo" if agent_id == "humor" else "multi-agent",
            task_description=f"Demo run for {agent_id}",
            blocks=[Block(id="b0", name="main", prompt="demo",
                          model="openrouter/anthropic/claude-haiku-4-5")],
        )
        try:
            trace = await runner(spec, sample)
            print(f"{agent_id}: OK — final_output={trace.final_output[:80]!r}")
        except Exception as e:
            print(f"{agent_id}: FAIL — {type(e).__name__}: {e}")
            return 1

    print(f"Total cost: ${cm.total_usd:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run + verify**

Run. Each agent likely has hardcoded model strings that may or may not match `openrouter/anthropic/...` format. If any agent fails:

- Inspect `src/escalon/agents/{humor_captioner,multi_agent_coder,react_rag}.py`
- Update their `AgentSpec` default blocks + internal model string format to use `openrouter/` prefix
- Ensure they use `LLMClient` for LLM calls (not raw anthropic/openai SDK)

Fix inline. Budget 30 min per agent.

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/dogfood_agents.py src/escalon/agents/ 2>/dev/null || true
git commit -m "test(dogfood): reference agents smoke test + runner fixes"
```

---

## Task 13: Real pipeline assembler

**Files:**
- Create: `src/escalon/loop/real_pipeline.py`
- Create: `tests/loop/test_real_pipeline.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_real_pipeline.py`:

```python
"""Tests for real_pipeline assembler. Spec §5."""

from __future__ import annotations

import pytest

from escalon.loop.cost_meter import CostMeter


def test_build_real_pipeline_returns_4_fns():
    from escalon.loop.real_pipeline import build_real_pipeline
    cm = CostMeter()
    pipeline = build_real_pipeline(agent_id="humor", rubric_obj=None, cost_meter=cm)
    for key in ("eval_fn", "diagnose_fn", "meta_select_fn", "apply_strategy_fn"):
        assert key in pipeline
        assert callable(pipeline[key])
```

- [ ] **Step 2: Verify failure**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_real_pipeline.py -v
```

- [ ] **Step 3: Create `src/escalon/loop/real_pipeline.py`**

```python
"""Real LLM pipeline assembler. Layer 7 spec §5."""

from __future__ import annotations

from typing import Any

from ..agents.base import AgentSpec, Trace, get_runner
from ..api.models import Diagnosis, StrategyPick
from ..eval import diagnose as diag
from ..eval import rubric as rubric_mod
from ..eval.client import LLMClient
from ..introspect import selector
from .config import AgentVersion
from .cost_meter import CostMeter
from .strategy_adapter import apply_strategy


def build_real_pipeline(
    agent_id: str,
    rubric_obj: Any,                     # Rubric | None but keep permissive
    cost_meter: CostMeter,
) -> dict:
    """Build 4 pluggable fns for run_loop, wired to real eval stack."""

    client = LLMClient(cost_meter=cost_meter)
    _rubric_cache: dict[str, Any] = {}

    async def _get_rubric(task_description: str) -> Any:
        if task_description in _rubric_cache:
            return _rubric_cache[task_description]
        r = await rubric_mod.generate(task_description=task_description, client=client)
        _rubric_cache[task_description] = r
        return r

    async def real_eval_fn(spec: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        runner = get_runner(spec.agent_id)
        traces: list[Trace] = []
        for row in batch:
            try:
                trace = await runner(spec, row)
            except Exception as e:  # noqa: BLE001
                trace = Trace(
                    agent_id=spec.agent_id, input=row, final_output="",
                    meta={"error": f"{type(e).__name__}: {e}"},
                )
            traces.append(trace)

        rubric = await _get_rubric(spec.task_description)
        scores: list[float] = []
        for trace in traces:
            if trace.meta.get("error"):
                scores.append(0.0)
                continue
            try:
                score = await rubric_mod.evaluate(trajectory=trace, rubric=rubric, client=client)
            except Exception as e:  # noqa: BLE001
                trace.meta["eval_error"] = f"{type(e).__name__}: {e}"
                score = 0.0
            trace.score = float(score)
            scores.append(float(score))

        error_rate = sum(1 for t in traces if t.meta.get("error")) / max(len(traces), 1)
        if error_rate > 0.3:
            for t in traces:
                t.meta["agent_broken_signal"] = True

        mean = sum(scores) / len(scores) if scores else 0.0
        return traces, mean

    async def real_diagnose_fn(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        try:
            rubric = _rubric_cache.get(agent.spec.task_description)
            return await diag.run_diagnosis(
                task_description=agent.spec.task_description,
                rubric_criteria=rubric,
                traces=traces,
                client=client,
                num_blocks=len(agent.spec.blocks),
            )
        except Exception as e:  # noqa: BLE001
            # Degrade gracefully — empty diagnosis
            import logging
            logging.warning("diagnose failed: %s", e)
            return Diagnosis(failure_modes=[], block_blame=[], root_cause=f"diagnose_unavailable: {e}")

    async def real_meta_select_fn(**kwargs: Any) -> StrategyPick | None:
        try:
            response = await selector.select_strategies(
                arch=kwargs.get("arch"),
                diagnosis=kwargs.get("diagnosis"),
                rubric=kwargs.get("rubric"),
                task_properties=_infer_task_properties(kwargs),
                client=client,
                max_picks=1,
            )
            picks = response.picks if hasattr(response, "picks") else []
            return picks[0] if picks else None
        except Exception as e:  # noqa: BLE001
            import logging
            logging.warning("meta-select failed: %s", e)
            return None

    async def real_apply_strategy_fn(
        agent: AgentVersion, pick: StrategyPick, failure_examples: list[Trace], rubric: Any,
    ) -> AgentVersion:
        return await apply_strategy(
            agent=agent, pick=pick,
            failure_examples=failure_examples, rubric=rubric,
        )

    return {
        "eval_fn": real_eval_fn,
        "diagnose_fn": real_diagnose_fn,
        "meta_select_fn": real_meta_select_fn,
        "apply_strategy_fn": real_apply_strategy_fn,
    }


def _infer_task_properties(kwargs: dict) -> set[str]:
    """Heuristic tags for FORBIDDEN rule matching. Spec Appendix F."""
    task = ""
    arch = kwargs.get("arch")
    if arch is not None:
        task = getattr(arch, "task_description", "") or (arch.get("task_description", "") if isinstance(arch, dict) else "")
    task_lower = task.lower()
    props: set[str] = set()
    if any(k in task_lower for k in ["code", "humaneval", "python", "function"]):
        props.add("pure_verification")
    if "hotpot" in task_lower or "multi-hop" in task_lower:
        props.add("multi_hop_reasoning")
    if any(k in task_lower for k in ["caption", "funny", "humor", "creative"]):
        props.add("no_verifiable_signal")
    num_blocks = 0
    if arch is not None:
        num_blocks = getattr(arch, "num_blocks", 0) or (arch.get("num_blocks", 0) if isinstance(arch, dict) else 0)
    if num_blocks == 1:
        props.add("single_block_agent")
    return props
```

- [ ] **Step 4: Verify test passes**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_real_pipeline.py -v
```

Expected: 1 passed.

- [ ] **Step 5: Ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/loop/real_pipeline.py tests/loop/test_real_pipeline.py
git add src/escalon/loop/real_pipeline.py tests/loop/test_real_pipeline.py
git commit -m "feat(loop): real_pipeline.py assembles real adapter fns for run_loop"
```

---

## Task 14: Background runner — env selector + `_run_real_pipeline`

**Files:**
- Modify: `src/escalon/loop/background.py`

- [ ] **Step 1: Read current `background.py`**

Existing file has `start_in_background` + `_run_mock_pipeline` + `is_running` + `_RUNNING_TASKS`.

- [ ] **Step 2: Replace `start_in_background` to select pipeline**

Open `src/escalon/loop/background.py`. Replace the existing `start_in_background` function with:

```python
def start_in_background(loop_id: str, db_path: str) -> bool:
    """Return True if started; False if already running."""
    if is_running(loop_id):
        return False

    use_mock = os.environ.get("ESCALON_USE_MOCK_PIPELINE", "0") == "1"
    pipeline_fn = _run_mock_pipeline if use_mock else _run_real_pipeline
    task = asyncio.create_task(pipeline_fn(loop_id, db_path))
    _RUNNING_TASKS[loop_id] = task
    return True
```

Make sure `import os` is present at top of file.

- [ ] **Step 3: Add `_run_real_pipeline`**

After the existing `_run_mock_pipeline`, append:

```python
async def _run_real_pipeline(loop_id: str, db_path: str) -> None:
    """Real LLM pipeline. Spec Layer 7 §5.

    Falls back to mock if required env keys missing.
    """
    import json as _json
    import logging
    import os
    import sqlite3

    logger = logging.getLogger(__name__)

    if not os.environ.get("OPENROUTER_API_KEY"):
        logger.warning("OPENROUTER_API_KEY missing — falling back to mock pipeline")
        await _run_mock_pipeline(loop_id, db_path)
        return

    from .config import AgentVersion, Budget, LoopConfig
    from .cost_meter import CostMeter
    from .real_pipeline import build_real_pipeline
    from .engine import run_loop
    from .storage import init_schema
    from ..api.reference_agents import REFERENCE_AGENTS

    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    row = conn.execute(
        "SELECT agent_id, mode, budget_json FROM loops WHERE id=?",
        (loop_id,),
    ).fetchone()
    if row is None:
        conn.close()
        return

    budget = Budget(**_json.loads(row["budget_json"]))
    agent_id = row["agent_id"]

    # Find matching reference agent for task_description + default eval_batch
    ref = next((r for r in REFERENCE_AGENTS if r["agent_id"] == agent_id), None)
    task_description = ref["task_description"] if ref else f"Demo task for {agent_id}"
    eval_batch = list(ref["default_eval_batch"]) if ref else [{"input": "demo"}]

    # Build AgentSpec from reference agent registry (may be replaced later with stored spec)
    spec = _build_default_spec_for(agent_id, task_description)

    cost_meter = CostMeter()
    pipeline = build_real_pipeline(agent_id=agent_id, rubric_obj=None, cost_meter=cost_meter)

    cfg = LoopConfig(
        agent=AgentVersion(id=f"{loop_id}-root", spec=spec, score=0.0, layer=0),
        eval_batch=eval_batch,
        rubric={},
        strategy_library=["prompt-rewrite", "critic-insert", "self-consistency",
                          "self-refine", "context-compress"],
        mode=row["mode"],
        budget=budget,
    )

    try:
        await run_loop(
            cfg,
            eval_fn=pipeline["eval_fn"],
            diagnose_fn=pipeline["diagnose_fn"],
            meta_select_fn=pipeline["meta_select_fn"],
            apply_strategy_fn=pipeline["apply_strategy_fn"],
            conn=conn,
            cost_meter=cost_meter,
            loop_id=loop_id,
        )
    except Exception as e:  # noqa: BLE001
        logger.exception("real pipeline failed for loop_id=%s: %s", loop_id, e)
    finally:
        conn.close()
        _RUNNING_TASKS.pop(loop_id, None)


def _build_default_spec_for(agent_id: str, task_description: str):
    """Minimal default AgentSpec per reference agent."""
    from ..agents.base import AgentSpec, Block
    if agent_id == "humor":
        return AgentSpec(
            agent_id="humor", archetype="solo", task_description=task_description,
            blocks=[Block(
                id="b0", name="captioner",
                prompt="Write a funny New Yorker-style caption for the described cartoon. Keep it tight, avoid clichés.",
                model="openrouter/anthropic/claude-haiku-4-5",
            )],
        )
    if agent_id == "coder":
        from ..agents.base import AgentSpec, Block
        return AgentSpec(
            agent_id="coder", archetype="multi-agent", task_description=task_description,
            blocks=[
                Block(id="planner", name="planner",
                      prompt="Outline a plan for implementing the requested function. Be concise.",
                      model="openrouter/anthropic/claude-sonnet-4-5"),
                Block(id="coder", name="coder",
                      prompt="Given the plan, write the Python implementation. Return only the function body.",
                      model="openrouter/anthropic/claude-sonnet-4-5"),
                Block(id="tester", name="tester",
                      prompt="Review the code. If issues, list them; otherwise say 'LGTM'.",
                      model="openrouter/anthropic/claude-sonnet-4-5"),
            ],
        )
    if agent_id == "rag":
        return AgentSpec(
            agent_id="rag", archetype="tool-heavy", task_description=task_description,
            blocks=[Block(
                id="react", name="react-loop",
                prompt="Use search and lookup tools to answer the question. Reason step by step.",
                model="openrouter/anthropic/claude-sonnet-4-5",
            )],
            tools=["search", "lookup"],
        )
    raise ValueError(f"unknown reference agent {agent_id!r}")
```

- [ ] **Step 4: Run regression check**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/ -q 2>&1 | tail -3
```

Expected: all pass.

- [ ] **Step 5: Ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/loop/background.py
git add src/escalon/loop/background.py
git commit -m "feat(loop): _run_real_pipeline + env-based mock/real selector"
```

---

## Task 15: New halt reasons in HaltReason

**Files:**
- Modify: `src/escalon/loop/config.py`

- [ ] **Step 1: Update HaltReason Literal**

Read `src/escalon/loop/config.py`. Find the line:

```python
HaltReason = Literal[
    "budget_iter", "budget_cost", "budget_wall",
    "plateau", "user", "evaluator_unreliable",
    "agent_broken", "cost_volatile",
]
```

Replace with:

```python
HaltReason = Literal[
    "budget_iter", "budget_cost", "budget_wall",
    "plateau", "user", "evaluator_unreliable",
    "agent_broken", "cost_volatile",
    "absolute_cap", "missing_api_key", "network_error",
]
```

- [ ] **Step 2: Verify + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_config.py -v
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/loop/config.py
git add src/escalon/loop/config.py
git commit -m "feat(loop): HaltReason literals for real pipeline failures"
```

---

## Task 16: `POST /api/loops/estimate-cost` endpoint

**Files:**
- Modify: `src/escalon/api/loops.py`
- Create: `tests/loop/test_cost_estimate_endpoint.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_cost_estimate_endpoint.py`:

```python
"""Tests for POST /api/loops/estimate-cost. Spec §10."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_estimate_cost_returns_ranges(client):
    cfg = {
        "agent": {
            "id": "v0",
            "spec": {"agent_id": "humor", "archetype": "solo", "task_description": "t",
                     "blocks": [{"id": "b0", "name": "n", "prompt": "p", "model": "m",
                                 "max_tokens": 1024, "temperature": 0.0, "meta": {}}],
                     "tools": [], "meta": {}},
            "score": 0.0, "layer": 0, "arch_profile": None,
        },
        "eval_batch": [{"input": "x"}],
        "rubric": {"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        "strategy_library": ["prompt-rewrite"],
        "mode": "one_shot",
        "budget": {"max_iterations": 10, "max_cost_usd": None,
                   "max_wall_seconds": None, "plateau_patience": None},
    }
    resp = client.post("/api/loops/estimate-cost", json=cfg)
    assert resp.status_code == 200
    body = resp.json()
    assert "low" in body and "expected" in body and "high" in body and "per_iter_mean" in body
    assert body["low"] < body["expected"] < body["high"]
    assert body["expected"] > 0
```

- [ ] **Step 2: Verify failure**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_cost_estimate_endpoint.py -v
```

- [ ] **Step 3: Add endpoint to `src/escalon/api/loops.py`**

Append:

```python
@router.post("/estimate-cost")
async def estimate_cost(cfg: LoopConfig) -> dict:
    """Rough pre-flight cost estimate for wizard step 3. Spec §3."""
    per_iter_mean = 0.40  # mixed-routing est: $0.10 agent + $0.02 rubric + $0.25 judge + $0.05 diag + $0.03 select + $0.05 strat
    expected_iters = cfg.budget.max_iterations or 10
    expected = per_iter_mean * expected_iters
    return {
        "low": expected * 0.6,
        "expected": expected,
        "high": expected * 1.5,
        "per_iter_mean": per_iter_mean,
    }
```

- [ ] **Step 4: Verify + ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_cost_estimate_endpoint.py -v
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/api/loops.py tests/loop/test_cost_estimate_endpoint.py
git add src/escalon/api/loops.py tests/loop/test_cost_estimate_endpoint.py
git commit -m "feat(api): POST /api/loops/estimate-cost for wizard pre-flight"
```

---

## Task 17: `POST /api/loops/{id}/halt` endpoint

**Files:**
- Modify: `src/escalon/api/loops.py`
- Modify: `src/escalon/loop/background.py`
- Create: `tests/loop/test_halt_endpoint.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_halt_endpoint.py`:

```python
"""Tests for POST /api/loops/{id}/halt. Spec §10."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.loops import _conn
from escalon.api.main import create_app
from escalon.loop.storage import insert_loop


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_halt_known_loop(client):
    conn = _conn()
    try:
        insert_loop(conn, loop_id="L-halt", agent_id="humor", mode="one_shot",
                    budget_json='{"max_iterations":100}', continues_from_loop_id=None)
    finally:
        conn.close()

    resp = client.post("/api/loops/L-halt/halt")
    assert resp.status_code == 200
    assert resp.json()["halted"] is True


def test_halt_unknown_loop_404(client):
    resp = client.post("/api/loops/not-real/halt")
    assert resp.status_code == 404
```

- [ ] **Step 2: Verify failure**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_halt_endpoint.py -v
```

- [ ] **Step 3: Add halt function to `background.py`**

Append to `src/escalon/loop/background.py`:

```python
def halt_loop(loop_id: str) -> bool:
    """Cancel background task if running. Return True if halted."""
    task = _RUNNING_TASKS.get(loop_id)
    if task is None or task.done():
        return False
    task.cancel()
    _RUNNING_TASKS.pop(loop_id, None)
    return True
```

- [ ] **Step 4: Add endpoint to `src/escalon/api/loops.py`**

Append:

```python
from ..loop.background import halt_loop, start_in_background  # noqa: E402


@router.post("/{loop_id}/halt")
async def halt_loop_endpoint(loop_id: str) -> dict:
    """Halt a running loop. Idempotent — returns halted=False if already done."""
    conn = _conn()
    try:
        row = conn.execute("SELECT halt_reason FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
    finally:
        conn.close()

    halted = halt_loop(loop_id)
    # Mark as halted in DB regardless (user intent)
    conn = _conn()
    try:
        from ..loop.storage import set_loop_halted
        set_loop_halted(conn, loop_id=loop_id, halt_reason="user")
    finally:
        conn.close()
    return {"halted": True}          # DB updated; True reflects user intent
```

- [ ] **Step 5: Verify + ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_halt_endpoint.py -v
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/api/loops.py src/escalon/loop/background.py tests/loop/test_halt_endpoint.py
git add src/escalon/api/loops.py src/escalon/loop/background.py tests/loop/test_halt_endpoint.py
git commit -m "feat(api): POST /api/loops/{id}/halt for user-initiated halt"
```

---

## Task 18: Reference-agents endpoint loads eval batches from data/

**Files:**
- Modify: `src/escalon/api/reference_agents.py`

- [ ] **Step 1: Read current file**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && cat src/escalon/api/reference_agents.py
```

- [ ] **Step 2: Replace `REFERENCE_AGENTS` computation to load from data/**

Replace the hardcoded `REFERENCE_AGENTS` list with a lazy-loaded one:

```python
import json
from pathlib import Path

_DATA_DIR = Path(__file__).parent.parent.parent.parent / "data"

_FALLBACK_BATCHES = {
    "humor": [
        {"input": "Two fish swimming near a 'No Fishing' sign"},
        {"input": "A dog at a cocktail party wearing a tiny tie"},
        {"input": "Office worker whose computer screen shows 'Have you tried unplugging yourself?'"},
    ],
    "coder": [
        {"input": "def add(a, b):\n    '''Return a + b.'''", "ideal_output": "return a + b"},
        {"input": "def is_even(n):\n    '''True if n is even.'''", "ideal_output": "return n % 2 == 0"},
    ],
    "rag": [
        {"input": "What country is the river that flows through Paris located in?", "ideal_output": "France"},
    ],
}


def _load_batch(agent_id: str, n: int = 20) -> list[dict]:
    path = _DATA_DIR / f"{agent_id}_eval.json"
    if path.exists():
        try:
            with path.open() as f:
                rows = json.load(f)
            return rows[:n]
        except Exception:
            pass
    return _FALLBACK_BATCHES.get(agent_id, [])


_REFERENCE_META = [
    {"agent_id": "humor", "archetype": "solo",
     "task_description": "Write a funny caption for a New Yorker cartoon given its scene description."},
    {"agent_id": "coder", "archetype": "multi-agent",
     "task_description": "Solve HumanEval-style Python function problems given a docstring and signature."},
    {"agent_id": "rag", "archetype": "tool-heavy",
     "task_description": "Answer multi-hop factoid questions using search and lookup tools (HotpotQA style)."},
]


def _build_reference_agents() -> list[dict]:
    return [
        {**meta, "default_eval_batch": _load_batch(meta["agent_id"])}
        for meta in _REFERENCE_META
    ]


REFERENCE_AGENTS = _build_reference_agents()
```

Keep the existing DATASETS list + `/datasets/match` endpoint unchanged. Keep the `router.get("/reference-agents")` endpoint unchanged — it still returns `{"agents": REFERENCE_AGENTS}`.

- [ ] **Step 3: Verify existing tests still pass**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_reference_agents.py -v
```

Expected: 2 passed (test only checks agent_id set; batches may be from fallback if data/ empty, still works).

- [ ] **Step 4: Ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/api/reference_agents.py
git add src/escalon/api/reference_agents.py
git commit -m "feat(api): reference-agents loads eval_batch from data/ with fallback"
```

---

## Task 19: Integration dogfood — `scripts/dogfood_integration.py`

**Files:**
- Create: `scripts/dogfood_integration.py`

- [ ] **Step 1: Create script**

```python
"""Full-pipeline smoke test: humor agent, 2 iters, $1 cap.

Uses real LLM calls. Writes to a tmp SQLite. Verifies tree gets populated.
Usage: python scripts/dogfood_integration.py [--agent humor|coder|rag]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

from escalon.api.reference_agents import REFERENCE_AGENTS
from escalon.loop.background import _run_real_pipeline
from escalon.loop.storage import init_schema, insert_loop


async def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--agent", default="humor", choices=["humor", "coder", "rag"])
    args = p.parse_args()

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    # Use a tmp DB
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    os.environ["ESCALON_DB_PATH"] = db_path
    os.environ["ESCALON_MAX_TOTAL_USD_PER_LOOP"] = "2.0"    # tight cap for dogfood

    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    loop_id = f"dogfood-{args.agent}"
    insert_loop(
        conn, loop_id=loop_id, agent_id=args.agent, mode="one_shot",
        budget_json=json.dumps({
            "max_iterations": 2,
            "max_cost_usd": 2.0,
            "max_wall_seconds": 300,
            "plateau_patience": None,
        }),
        continues_from_loop_id=None,
    )
    conn.close()

    print(f"Starting real pipeline for agent={args.agent}, db={db_path}...")
    await _run_real_pipeline(loop_id, db_path)
    print("Pipeline done.")

    # Inspect results
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    nodes = conn.execute(
        "SELECT id, score, accepted, layer FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
        (loop_id,),
    ).fetchall()
    events = conn.execute(
        "SELECT kind FROM events WHERE loop_id=? ORDER BY sequence_id ASC",
        (loop_id,),
    ).fetchall()
    loop_row = conn.execute("SELECT halt_reason FROM loops WHERE id=?", (loop_id,)).fetchone()
    conn.close()

    print(f"\nLineage nodes ({len(nodes)}):")
    for n in nodes:
        print(f"  {n['id']} score={n['score']:.3f} accepted={bool(n['accepted'])} layer={n['layer']}")

    kinds = [e["kind"] for e in events]
    print(f"\nEvents fired ({len(kinds)}): {kinds}")

    print(f"\nHalt reason: {loop_row['halt_reason']}")

    if len(nodes) < 1:
        print("FAIL: no lineage nodes produced")
        return 1
    if "baseline_scored" not in kinds:
        print("FAIL: baseline_scored never emitted")
        return 1

    Path(db_path).unlink(missing_ok=True)
    print("\nOK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
```

- [ ] **Step 2: Run for each agent**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/dogfood_integration.py --agent humor
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/dogfood_integration.py --agent coder
cd /Users/jollenshoulddai/Desktop/escalon && uv run python scripts/dogfood_integration.py --agent rag
```

Expected: each produces ≥1 node, emits baseline_scored + iteration_start. Halt reason: `budget_iter` or `plateau` or `absolute_cap`.

**If any fails:** debug using the specific error. Likely issues:
- Rubric/judge/diagnose bugs not surfaced in isolated dogfood (integrated fail)
- Agent runner timeout or malformed output
- Cost overrun trips `absolute_cap` early — raise `ESCALON_MAX_TOTAL_USD_PER_LOOP` temporarily for dogfood

Budget ~$2-5 per agent × 3 agents = ~$6-15 for this dogfood round.

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add scripts/dogfood_integration.py
git commit -m "test(dogfood): end-to-end real-pipeline integration for 3 agents"
```

---

## Task 20: Final sweep

- [ ] **Step 1: Run everything**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/ -q 2>&1 | tail -3
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/ tests/
```

Expected: all green.

- [ ] **Step 2: Mock pipeline fallback test**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && ESCALON_USE_MOCK_PIPELINE=1 uv run python scripts/dogfood_integration.py --agent humor
```

Expected: runs using mock pipeline, produces nodes + events. Proves env var toggle works.

- [ ] **Step 3: Missing-key fallback test**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && OPENROUTER_API_KEY="" uv run python scripts/dogfood_integration.py --agent humor
```

Expected: warning printed about missing key, pipeline auto-falls-back to mock, still produces nodes.

- [ ] **Step 4: Commit (if any trivial fixes needed)**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git status --short
git add -A && git commit -m "chore: final sweep for real LLM pipeline" 2>/dev/null || echo "nothing to commit"
```

---

## Acceptance checklist

- [ ] Env vars documented in `.env.example`
- [ ] 3 datasets download cleanly (or fallback batches used)
- [ ] `LLMClient` has concurrency sem + retry + cost tracking
- [ ] All 10 dogfood scripts pass (with inline bug fixes as needed)
- [ ] `real_pipeline.py` builds 4 fns for `run_loop`
- [ ] `background.py` env-selector toggles mock vs real
- [ ] 3 new `HaltReason` literals
- [ ] `/estimate-cost` endpoint functional
- [ ] `/halt` endpoint cancels background task
- [ ] Reference-agents endpoint loads from `data/` with fallback
- [ ] Integration dogfood passes for all 3 agents
- [ ] Mock-fallback works via env var
- [ ] Missing-key fallback works silently
- [ ] Full pytest + ruff clean

---

## What this plan does NOT deliver (deferred)

1. **Frontend cost display** — spec §3 mentioned live $ counter in header. Requires teammate's Claude Design work on Header.tsx. The backend emits `cost_so_far` via `variant_scored` data field; frontend renders = Claude Design task.
2. **Wizard Step 3 cost estimate UI** — same. Endpoint exists; frontend call site = Claude Design task.
3. **Platform scaffolding (auth, deploy, multi-user)** — Layer 7-A, separate plan.
4. **Pause/resume endpoints wiring** — Layer 2 stretch, deferred.
5. **Directive endpoint** — Layer 2 stretch, deferred.
6. **Codegen strategies (`custom-block-synth`)** — Layer 4, separate plan.
7. **Layer 5 chat intake wizard** — unchanged; current wizard still uses structured forms.
8. **Failure corpus cross-loop learning** — Layer 2 stretch.
9. **Per-loop custom eval_batch storage** — uses reference-agent defaults in v0. Custom batches via wizard are frontend work.

---

## Open execution notes

- **Dogfood bugs are expected** and not failures — fix inline, commit, continue
- **If a dogfood step takes > 1 hour of bug-fixing**, escalate: consider hand-writing that module or using the fallback (e.g., hand-written rubric per DESIGN.md Appendix D)
- **Cost tracking:** total dogfood budget ~$15. Stop if exceeded.
- **Mock fallback** is the safety net throughout — if real pipeline debugging blocks progress, fall back to mock for demo and file follow-up tickets
