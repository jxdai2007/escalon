"""DESIGN §5.7 + App C — prompt-rewrite strategy."""

from __future__ import annotations

import logging
import re

from ..agents.base import AgentSpec, Trace
from ..config import RUBRIC_JUDGE_MODEL
from ..eval.client import LLMClient
from .base import register

logger = logging.getLogger(__name__)

REWRITE_SYSTEM = (
    "You are an expert prompt engineer. "
    "Given a system prompt and failure examples, rewrite the system prompt so the block "
    "avoids the observed failure patterns. "
    "Return ONLY the new system prompt text — no fences, no preamble, no explanation."
)

_FENCE_RE = re.compile(r"^```[^\n]*\n?|```$", re.MULTILINE)


def _strip_fences(text: str) -> str:
    return _FENCE_RE.sub("", text).strip()


def _collect_excerpts(target: str, traces: list[Trace], max_n: int = 5) -> list[dict[str, str]]:
    excerpts = []
    for trace in traces[:max_n]:
        block_output = next(
            (s.output for s in trace.steps if s.block_id == target),
            None,
        )
        excerpts.append({
            "final_output": trace.final_output,
            "block_output": block_output or "(not recorded)",
        })
    return excerpts


def _build_rewrite_message(
    original_prompt: str,
    task_description: str,
    target: str,
    excerpts: list[dict[str, str]],
) -> str:
    parts = [
        f"TASK:\n{task_description}",
        f"TARGET BLOCK: {target}",
        f"ORIGINAL SYSTEM PROMPT:\n{original_prompt}",
    ]

    if excerpts:
        failure_lines = []
        for i, ex in enumerate(excerpts, 1):
            failure_lines.append(
                f"  [{i}] block output: {ex['block_output']}\n"
                f"       final output: {ex['final_output']}"
            )
        parts.append("FAILURE EXAMPLES:\n" + "\n".join(failure_lines))
    else:
        parts.append("FAILURE EXAMPLES:\n  (no failure examples provided)")

    parts.append(
        "Rewrite the system prompt to address the failure patterns above. "
        "Return only the new prompt text."
    )

    return "\n\n".join(parts)


@register("prompt-rewrite")
async def apply(agent: AgentSpec, target: str, failure_examples: list[Trace]) -> AgentSpec:
    if not agent.blocks:
        return agent

    # Resolve which block to rewrite; fall back to first block when target is unknown.
    block_ids = {b.id for b in agent.blocks}
    effective_target = target if target in block_ids else agent.blocks[0].id
    block = next(b for b in agent.blocks if b.id == effective_target)

    excerpts = _collect_excerpts(effective_target, failure_examples)
    rewrite_msg = _build_rewrite_message(
        original_prompt=block.prompt,
        task_description=agent.task_description,
        target=effective_target,
        excerpts=excerpts,
    )

    try:
        raw = await LLMClient().complete(
            RUBRIC_JUDGE_MODEL,
            messages=[{"role": "user", "content": rewrite_msg}],
            max_tokens=600,
            temperature=0.2,
            system=REWRITE_SYSTEM,
        )
    except Exception:
        logger.exception("prompt-rewrite LLM call failed for block=%r", effective_target)
        return agent

    new_prompt = _strip_fences(raw)
    return agent.with_block(effective_target, prompt=new_prompt)
