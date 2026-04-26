"""context-compress strategy — DESIGN §5.7 + App C.

RECOMP-style abstractive summarization injected before a target block.
Reference: Xu et al. 2310.04408 RECOMP (Improving Retrieval Augmented Generation
through Compression and Selective Augmentation).

HARDCODED FORBIDDEN on multi_hop_reasoning tasks (meta-selector enforces via
src/escalon/introspect/rules.py: faithfulness drops 80→67% on HotpotQA).

This strategy does NOT make LLM calls at apply time. It inserts a summarizer
Block whose prompt instructs the runtime to compress context before the target
block executes. The NO_CONTEXT sentinel lets runners skip injection when context
is empty or irrelevant.
"""

from __future__ import annotations

from ..agents.base import AgentSpec, Block, Trace
from ..config import SUMMARIZER_MODEL
from .base import register


@register("context-compress")
async def apply(
    agent: AgentSpec,
    target: str,
    failure_examples: list[Trace],
) -> AgentSpec:
    """Insert a RECOMP-style summarizer block immediately before *target*.

    Args:
        agent: The agent spec to modify (not mutated — a new spec is returned).
        target: ID of the block to compress context for. If the ID is not found
                or equals ``"whole_agent"``, the summarizer is placed before the
                first block.
        failure_examples: Unused at apply time; available for future use.

    Returns:
        A new AgentSpec with the summarizer block inserted.
    """
    # Resolve target block — fall back to first block on miss or whole_agent.
    target_block: Block | None = None
    if target != "whole_agent":
        for b in agent.blocks:
            if b.id == target:
                target_block = b
                break

    if target_block is None:
        # Unknown target or whole_agent → use first block.
        target_block = agent.blocks[0]

    summarizer_id = f"summarize_before_{target_block.id}"

    prompt = (
        f"Summarize the following context in roughly 20% of its length, "
        f"preserving ONLY facts needed for this task: {agent.task_description}. "
        f"If context is empty or irrelevant, output the sentinel token: NO_CONTEXT."
    )

    summarizer = Block(
        id=summarizer_id,
        name=summarizer_id,
        prompt=prompt,
        model=SUMMARIZER_MODEL,
        max_tokens=400,
        temperature=0.0,
        meta={
            "is_summarizer": True,
            "summarizes_for_block_id": target_block.id,
            "compression_ratio": 0.2,
        },
    )

    return agent.insert_before(target_block.id, summarizer)
