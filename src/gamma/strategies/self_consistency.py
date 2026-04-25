"""Self-consistency strategy — DESIGN §5.7 + App C.

Wraps a target block for N=3 sampling + majority-vote aggregation at runtime.
This is PURE CONFIG: no LLM calls. The runner (DESIGN §5.8) performs the actual
sampling and aggregation based on the meta flags set here.

Aggregator selection is inferred from agent.meta["rubric_key"]:
  "coder" | "rag"   → "exact_match"  (verifiable signal)
  anything else     → "llm_vote"     (LLM picks best of N)

The forbidden rule ("self-consistency", "no_verifiable_signal") is enforced
upstream by the meta-selector's hardcoded rules module — this strategy does not
re-check it.
"""

from __future__ import annotations

from ..agents.base import AgentSpec, Trace
from .base import register

_N_SAMPLES: int = 3
_TEMPERATURE_OVERRIDE: float = 0.8

_EXACT_MATCH_RUBRICS: frozenset[str] = frozenset({"coder", "rag"})


def _infer_aggregator(agent: AgentSpec) -> str:
    """Return "exact_match" for verifiable rubrics, "llm_vote" otherwise."""
    rubric_key: str = agent.meta.get("rubric_key", "")
    if rubric_key in _EXACT_MATCH_RUBRICS:
        return "exact_match"
    return "llm_vote"


def _resolve_target(agent: AgentSpec, target: str) -> str:
    """Return the block id to annotate.

    Falls back to the first block when:
      - target == "whole_agent"
      - no block with that id exists
    """
    if target != "whole_agent":
        for block in agent.blocks:
            if block.id == target:
                return target
    # fallback — first block
    if agent.blocks:
        return agent.blocks[0].id
    return target  # no blocks at all; with_block will be a no-op


@register("self-consistency")
async def apply(
    agent: AgentSpec,
    target: str,
    failure_examples: list[Trace],
) -> AgentSpec:
    """Encode self-consistency intent in the target block's meta.

    Returns a new AgentSpec where the target block carries:
      - self_consistency_n: 3
      - aggregator: "exact_match" | "llm_vote"
      - temperature_override: 0.8

    The original agent is never mutated.
    """
    target_id = _resolve_target(agent, target)
    aggregator = _infer_aggregator(agent)

    return agent.with_block(
        target_id,
        meta={
            "self_consistency_n": _N_SAMPLES,
            "aggregator": aggregator,
            "temperature_override": _TEMPERATURE_OVERRIDE,
        },
    )
