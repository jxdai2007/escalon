"""LLM-based intent -> task list expander.

Used by `POST /api/bakeoffs` when source="intent" (creates a bake-off in the
background) AND by `POST /api/intake/expand-tasks` (transient, no persistence)
when the wizard needs a preview list of tasks before final submission.

A single Sonnet call generates a small rubric (criteria + weights) AND a list
of `n` representative tasks for the described agent. Each task is shaped into
a `BakeoffTask`.

Spec §4.12. Mirrors the pattern of `src/escalon/intake/spec_inference.py`.
"""

from __future__ import annotations

import json
import logging
import uuid

from escalon.api.models import Rubric, RubricCriterion
from escalon.bakeoff.config import BakeoffTask
from escalon.eval.openrouter_client import OpenRouterClient

log = logging.getLogger(__name__)

DEFAULT_MODEL = "anthropic/claude-sonnet-4-5"
DEFAULT_N_TASKS = 8

_PROMPT_TEMPLATE = """You are designing a benchmark for an AI agent. The user
described what they want the agent to do. Your job is to (a) propose a small
rubric of criteria that captures success for this kind of agent, and (b)
generate {n} representative tasks the agent should be able to handle. Each
task is one *input* the agent will see at runtime.

USER DESCRIPTION:
{description}

USER VALUES:
{values_text}

Output JSON ONLY in this schema:

{{
  "rubric": {{
    "criteria": [
      {{"name": "<short>", "description": "<one line>", "weight": <0..1>}}
    ]
  }},
  "tasks": [
    {{"title": "<short>", "input": "<the input the agent will see>", "ideal_output": null}}
  ]
}}

Constraints:
- 3-6 criteria. Weights should sum to ~1.0.
- Exactly {n} tasks. Each task `input` is a complete user-facing prompt.
- ideal_output is null unless you can produce one with high confidence.
- Output must be parseable JSON, no commentary.
"""


def _fallback_task(description: str) -> BakeoffTask:
    return BakeoffTask(
        id=f"intent-fallback-{uuid.uuid4().hex[:8]}",
        title="FALLBACK — manually edit me",
        task_type="creative",
        input=description or "(no description)",
        ideal_output=None,
        ideal_output_source="llm",
        rubric=Rubric(criteria=[
            RubricCriterion(name="quality", description="overall output quality", weight=1.0),
        ]),
        source_files=[],
        accepted=True,
    )


async def expand_intent_to_tasks(
    *,
    description: str,
    values_text: str | None,
    n: int = DEFAULT_N_TASKS,
    client: OpenRouterClient | None = None,
    model: str = DEFAULT_MODEL,
) -> list[BakeoffTask]:
    """Expand a free-text agent description into a benchmark task list.

    Returns a list of `BakeoffTask` ready to persist. On LLM/JSON failure or
    zero-task output, returns a single placeholder task with a generic
    "quality" rubric so the caller can still create the bake-off.
    """
    cli = client if client is not None else OpenRouterClient()
    prompt = _PROMPT_TEMPLATE.format(
        n=n,
        description=(description or "").strip() or "(no description provided)",
        values_text=(values_text or "").strip() or "(none specified)",
    )

    try:
        result = await cli.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2048,
            temperature=0.3,
        )
        parsed = json.loads(result.content)
        rubric_payload = parsed["rubric"]
        tasks_payload = parsed["tasks"]
        rubric = Rubric(criteria=[
            RubricCriterion(**c) for c in rubric_payload["criteria"]
        ])
        out: list[BakeoffTask] = []
        for t in tasks_payload[:n]:
            out.append(BakeoffTask(
                id=f"intent-{uuid.uuid4().hex[:8]}",
                title=t["title"],
                task_type="creative",
                input=t["input"],
                ideal_output=t.get("ideal_output"),
                ideal_output_source="llm",
                rubric=rubric,
                source_files=[],
                accepted=True,
            ))
        if not out:
            raise ValueError("LLM returned zero tasks")
        return out
    except Exception as e:  # noqa: BLE001 — broad on purpose; we always fall back
        log.warning("intent_expander fell back to placeholder: %s", e)
        return [_fallback_task(description)]
