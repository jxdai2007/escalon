"""DESIGN §5.7 + App C — self-refine strategy (Madaan et al. 2303.17651).

Wraps target block with a reflect→revise loop (max_iters=3, per §5.7).
FORBIDDEN on math_reasoning and pure_verification — enforced by meta-selector rules,
not here.
"""

from __future__ import annotations

from escalon.agents.base import AgentSpec, Trace
from escalon.config import RUBRIC_JUDGE_MODEL
from escalon.eval.client import LLMClient
from escalon.strategies.base import register

_FALLBACK_REFLECTION = (
    "Review the output for errors and unclear sections. "
    "List 1-2 concrete issues. If no issues, say 'OK'."
)

_client = LLMClient()


def _target_block_id(agent: AgentSpec, target: str) -> str:
    if target != "whole_agent":
        for b in agent.blocks:
            if b.id == target:
                return b.id
    return agent.blocks[-1].id


def _build_prompt(agent: AgentSpec, block_prompt: str, failure_examples: list[Trace]) -> list[dict[str, str]]:
    excerpts = [
        t.final_output for t in failure_examples[:3] if t.final_output
    ]
    excerpt_text = "\n".join(f"- {e[:300]}" for e in excerpts) if excerpts else "(none)"
    return [
        {
            "role": "user",
            "content": (
                f"You are helping design a self-refinement loop for an LLM agent.\n\n"
                f"Agent task: {agent.task_description}\n\n"
                f"Target block prompt:\n{block_prompt}\n\n"
                f"Recent failure output excerpts:\n{excerpt_text}\n\n"
                "Write a 2-4 sentence reflection template that will be shown to the agent "
                "after it produces an output. The template should name the agent's task, "
                "flag concrete things to watch for based on the failures, and instruct the "
                "agent to list 1-2 specific issues or say 'OK' if the output looks good."
            ),
        }
    ]


@register("self-refine")
async def apply(agent: AgentSpec, target: str, failure_examples: list[Trace]) -> AgentSpec:
    target_id = _target_block_id(agent, target)
    block = next(b for b in agent.blocks if b.id == target_id)

    try:
        messages = _build_prompt(agent, block.prompt, failure_examples)
        reflection_text = await _client.complete(
            RUBRIC_JUDGE_MODEL,
            messages,
            max_tokens=256,
            temperature=0.0,
        )
        reflection_text = reflection_text.strip() or _FALLBACK_REFLECTION
    except Exception:
        reflection_text = _FALLBACK_REFLECTION

    return agent.with_block(
        target_id,
        meta={
            "self_refine_max_iters": 3,
            "reflection_prompt": reflection_text,
        },
    )
