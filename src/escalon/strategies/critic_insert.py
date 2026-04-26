"""DESIGN §5.7 + App C — critic-insert strategy.

Inserts a critic block immediately after a target block.  The critic reads the
target's output, checks it against the task description, and returns a JSON
verdict so the runner can invoke a revise-if-flagged loop.
"""

from __future__ import annotations

import logging

from ..agents.base import AgentSpec, Block, Trace
from ..config import AGENT_BLOCK_MODEL
from ..eval.client import LLMClient
from .base import register

log = logging.getLogger(__name__)

_FALLBACK_TEMPLATE = (
    "You are a critic. Given the output of block {target}, check if it meets"
    " the task: {task_description}. Return JSON"
    " {{'verdict': 'ok'|'flag', 'issue': '...'}}."
)

_META_PROMPT = """\
You are generating a critic prompt for an LLM agent pipeline.

Target block id: {target_id}
Target block name: {target_name}
Task description: {task_description}

The critic block will receive the output of the target block and must verify it
against the task description.  It should return JSON with keys:
  "verdict": "ok" | "flag"
  "issue":   short explanation if flagged, else ""

Failure examples (up to 3) from real runs — use these to calibrate what to watch for:
{failure_excerpts}

Write the critic's system prompt now.  Be concise and specific.  Do NOT include
any extra prose — output only the system prompt text.
"""


def _resolve_target(agent: AgentSpec, target: str) -> Block:
    if target != "whole_agent":
        for b in agent.blocks:
            if b.id == target:
                return b
    return agent.blocks[-1]


def _failure_excerpts(failure_examples: list[Trace], n: int = 3) -> str:
    excerpts: list[str] = []
    for trace in failure_examples[:n]:
        text = trace.final_output[:300].strip()
        if text:
            excerpts.append(f"- {text}")
    return "\n".join(excerpts) if excerpts else "(no failure examples provided)"


@register("critic-insert")
async def apply(
    agent: AgentSpec,
    target: str,
    failure_examples: list[Trace],
) -> AgentSpec:
    """Insert a critic block after `target`.  Returns a new AgentSpec; input is unchanged."""
    target_block = _resolve_target(agent, target)
    client = LLMClient()

    try:
        critic_prompt = await client.complete(
            AGENT_BLOCK_MODEL,
            [
                {
                    "role": "user",
                    "content": _META_PROMPT.format(
                        target_id=target_block.id,
                        target_name=target_block.name,
                        task_description=agent.task_description,
                        failure_excerpts=_failure_excerpts(failure_examples),
                    ),
                }
            ],
            max_tokens=500,
            temperature=0.0,
        )
    except Exception:
        log.warning("LLM call failed in critic-insert; using fallback prompt.", exc_info=True)
        critic_prompt = _FALLBACK_TEMPLATE.format(
            target=target_block.id,
            task_description=agent.task_description,
        )

    critic_block = Block(
        id=f"critic_of_{target_block.id}",
        name=f"critic_of_{target_block.id}",
        prompt=critic_prompt,
        model=AGENT_BLOCK_MODEL,
        max_tokens=500,
        temperature=0.0,
        meta={
            "is_critic": True,
            "critiques_block_id": target_block.id,
            "behavior": "revise_if_flagged",
        },
    )

    return agent.insert_after(target_block.id, critic_block)
