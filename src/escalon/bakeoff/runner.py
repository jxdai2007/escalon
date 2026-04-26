from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Awaitable, Callable, Protocol

from escalon.agents.base import Trace, TraceStep
from escalon.bakeoff.config import BakeoffTask, BakeoffResult
from escalon.bakeoff.storage import BakeoffStorage
from escalon.eval.base import Evaluator


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ExecResult:
    """Structured output from OpenRouterExecutor.run_with_metrics."""

    content: str
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0
    latency_ms: int = 0


class Executor(Protocol):
    async def run(self, model: str, prompt: str) -> str: ...


def _build_trace(model: str, task_input: str, output: str) -> Trace:
    """Build a escalon Trace from a bake-off cell so rubric/council evaluators can score it.

    Uses input={"task": ...} so RubricEvaluator's task_description extraction (which reads
    `trace.input.get("task", "")`) works. Bake-off "prompt" is the rubric "task".
    """
    return Trace(
        agent_id=model,
        input={"task": task_input},
        steps=[TraceStep(
            block_id="exec",
            block_name="executor",
            input_summary=task_input[:200],
            output=output,
        )],
        final_output=output,
    )


async def run_bakeoff(
    *,
    bakeoff_id: str,
    models: list[str],
    tasks: list[BakeoffTask],
    executor: Executor,
    evaluator: Evaluator,
    storage: BakeoffStorage,
    concurrency: int = 16,
    on_progress: Callable[[dict], Awaitable[None]] | None = None,
    halt_check: Callable[[], bool] | None = None,
) -> None:
    storage.update_bakeoff_status(
        bakeoff_id, status="running",
        progress={"completed": 0, "total": len(models) * len(tasks), "errored": 0},
    )

    sem = asyncio.Semaphore(concurrency)
    completed = 0
    errored = 0
    total = len(models) * len(tasks)

    async def _run_cell(model: str, task: BakeoffTask) -> None:
        nonlocal completed, errored
        async with sem:
            if halt_check and halt_check():
                return
            cell_start = time.perf_counter()
            try:
                output = await executor.run(model, task.input)
                trace = _build_trace(model, task.input, output)
                eval_result = await evaluator.score(trace, task.rubric, ideal_output=task.ideal_output)
                latency_ms = int((time.perf_counter() - cell_start) * 1000)

                result = BakeoffResult(
                    bakeoff_id=bakeoff_id, task_id=task.id, model=model,
                    score=eval_result.score,
                    per_criterion=eval_result.per_criterion,
                    cost_usd=eval_result.cost_usd,
                    latency_ms=latency_ms,
                    output=output,
                    eval_metadata=eval_result.metadata,
                    completed_at=_utcnow(),
                )
                storage.insert_result(result)
                completed += 1
                if on_progress:
                    await on_progress({"event": "cell_done", "task_id": task.id, "model": model, "score": eval_result.score})
            except Exception as e:
                errored += 1
                if on_progress:
                    await on_progress({"event": "cell_error", "task_id": task.id, "model": model, "error": str(e)[:200]})
            finally:
                storage.update_bakeoff_status(
                    bakeoff_id, status="running",
                    progress={"completed": completed, "total": total, "errored": errored},
                )

    coros = [_run_cell(m, t) for m in models for t in tasks if t.accepted]
    await asyncio.gather(*coros)

    storage.update_bakeoff_status(
        bakeoff_id,
        status="complete",
        progress={"completed": completed, "total": total, "errored": errored},
        completed_at=_utcnow(),
    )
    if on_progress:
        await on_progress({"event": "bakeoff_complete", "completed": completed, "errored": errored})


# === OpenRouter executor (T6) — bundled here for cohesion ===

from escalon.eval.openrouter_client import OpenRouterClient


class OpenRouterExecutor:
    def __init__(self, client: OpenRouterClient | None = None):
        self._client = client

    @property
    def client(self) -> OpenRouterClient:
        if self._client is None:
            self._client = OpenRouterClient()
        return self._client

    async def run_with_metrics(
        self, model: str, prompt: str, max_tokens: int = 2048
    ) -> ExecResult:
        t0 = time.perf_counter()
        chat = await self.client.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=0.0,
        )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        # Reasoning tokens: check raw response if available (o1 / Gemini 2.5)
        reasoning_tokens = 0
        if chat.raw:
            usage = chat.raw.get("usage", {})
            details = usage.get("completion_tokens_details", {}) or {}
            reasoning_tokens = details.get("reasoning_tokens", 0) or 0
            if not reasoning_tokens:
                reasoning_tokens = usage.get("thoughts_token_count", 0) or 0
        return ExecResult(
            content=chat.content,
            tokens_in=chat.tokens_in,
            tokens_out=chat.tokens_out,
            reasoning_tokens=reasoning_tokens,
            latency_ms=latency_ms,
        )

    async def run(self, model: str, prompt: str) -> str:
        result = await self.run_with_metrics(model, prompt)
        return result.content
