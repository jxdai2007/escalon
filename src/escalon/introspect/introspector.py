"""Introspector — DESIGN §5.1 — Introspector.

Classifies an AgentSpec into an ArchProfile consumed by the meta-selector (§5.6).
Primary path: pure heuristic from the spec fields (no LLM call required for the 3
reference agents). Bonus export: classify_via_llm for unknown/custom agents.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from escalon.agents.base import AgentSpec, Trace
from escalon.api.models import ArchProfile
from escalon.introspect.rules import infer_task_properties  # noqa: F401 — re-exported

if TYPE_CHECKING:
    from escalon.eval.client import LLMClient

Archetype = Literal["solo", "multi-agent", "tool-heavy", "rag-heavy", "hybrid"]

_VALID_ARCHETYPES: frozenset[str] = frozenset(
    {"solo", "multi-agent", "tool-heavy", "rag-heavy", "hybrid"}
)


def _heuristic_archetype(
    num_blocks: int,
    num_tools: int,
    uses_retrieval: bool,
) -> Archetype:
    """Decision tree from DESIGN §5.1."""
    if num_tools > 0 and uses_retrieval:
        return "rag-heavy"
    if num_tools > 0:
        return "tool-heavy"
    if num_blocks == 1:
        return "solo"
    return "multi-agent"


async def introspect(
    spec: AgentSpec,
    example_trace: Trace | None = None,
) -> ArchProfile:
    """Classify *spec* into an ArchProfile.

    Primary path is heuristic (no LLM). If *example_trace* is provided, derive
    avg_turns and avg_tokens_per_run from it; otherwise fall back to structural
    estimates.

    Args:
        spec: Declarative agent spec.
        example_trace: Optional single-run trace for token/turn stats.

    Returns:
        Populated ArchProfile (see DESIGN §5.1).
    """
    num_blocks: int = len(spec.blocks)
    num_tools: int = len(spec.tools)
    uses_retrieval: bool = bool(spec.meta.get("uses_retrieval")) or ("search" in spec.tools)
    uses_memory: bool = bool(spec.meta.get("uses_memory"))
    max_context_len: int = int(spec.meta.get("max_context_len", 0))

    archetype: Archetype = _heuristic_archetype(num_blocks, num_tools, uses_retrieval)

    if example_trace is not None:
        avg_turns: int = len(example_trace.steps)
        avg_tokens_per_run: int = sum(
            s.tokens_in + s.tokens_out for s in example_trace.steps
        )
    else:
        avg_turns = num_blocks
        avg_tokens_per_run = 0

    return ArchProfile(
        archetype=archetype,
        num_blocks=num_blocks,
        num_tools=num_tools,
        max_context_len=max_context_len,
        uses_memory=uses_memory,
        uses_retrieval=uses_retrieval,
        avg_tokens_per_run=avg_tokens_per_run,
        avg_turns=avg_turns,
    )


# ---------------------------------------------------------------------------
# Bonus: LLM-based archetype classifier for unknown/custom agents
# ---------------------------------------------------------------------------

_CLASSIFY_PROMPT = """You are escalon, an architecture-aware meta-optimizer.
Given an agent spec summary, return ONLY one of these archetypes (exact string):
  solo | multi-agent | tool-heavy | rag-heavy | hybrid

Agent name: {agent_id}
Task: {task_description}
Blocks: {num_blocks}
Tools: {tools}
Uses retrieval: {uses_retrieval}
Uses memory: {uses_memory}

Reply with exactly one archetype word."""


async def classify_via_llm(
    spec: AgentSpec,
    client: LLMClient | None = None,
) -> str:
    """Use an LLM (RUBRIC_JUDGE_MODEL / Sonnet) to classify the archetype.

    Accepts an optional *client* for testing / dependency injection. Falls back to
    a fresh LLMClient() when None. Returns a validated archetype string; on failure
    returns the heuristic result.
    """
    from escalon.config import RUBRIC_JUDGE_MODEL

    if client is None:
        from escalon.eval.client import LLMClient
        client = LLMClient()

    prompt = _CLASSIFY_PROMPT.format(
        agent_id=spec.agent_id,
        task_description=spec.task_description[:200],
        num_blocks=len(spec.blocks),
        tools=", ".join(spec.tools) or "none",
        uses_retrieval=bool(spec.meta.get("uses_retrieval")) or ("search" in spec.tools),
        uses_memory=bool(spec.meta.get("uses_memory")),
    )

    raw: str = await client.complete(
        RUBRIC_JUDGE_MODEL,
        [{"role": "user", "content": prompt}],
        max_tokens=16,
        temperature=0.0,
    )
    candidate = raw.strip().lower().strip(".")
    if candidate in _VALID_ARCHETYPES:
        return candidate

    # Fallback to heuristic if the LLM returned garbage.
    return _heuristic_archetype(
        num_blocks=len(spec.blocks),
        num_tools=len(spec.tools),
        uses_retrieval=bool(spec.meta.get("uses_retrieval")) or ("search" in spec.tools),
    )
