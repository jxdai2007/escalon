"""Agent specification and trace types.

Strategies (DESIGN §5.7) take an `AgentSpec` and return a modified `AgentSpec`.
Runners execute a spec on an input row, producing a `Trace` the rubric eval'r and
diagnoser consume.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Block:
    """One execution step in the agent's pipeline (planner / coder / tester / tool / etc.).

    `meta` carries strategy-aware runtime flags the runner interprets:
      - self_consistency_n: int     — wrap with N-sample majority
      - self_refine_max_iters: int  — wrap with reflect-revise loop
      - is_critic: bool             — critic block behaviour
      - is_summarizer: bool         — context-compress summarizer
    """

    id: str
    name: str
    prompt: str                      # system prompt (or user template) for this block
    model: str                       # ModelSpec string, e.g. "openrouter/anthropic/claude-sonnet-4-5"
    max_tokens: int = 1024
    temperature: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentSpec:
    """Declarative spec. Strategies mutate this; runners execute it."""

    agent_id: str                    # "humor" | "coder" | "rag" | uuid
    archetype: str                   # "solo" | "multi-agent" | "tool-heavy" | "rag-heavy"
    task_description: str
    blocks: list[Block] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def with_block(self, block_id: str, **updates: Any) -> AgentSpec:
        """Return a copy with one block replaced by a partial update.

        `meta` updates are MERGED into the existing block meta (set to None to clear a key).
        """
        new_blocks = []
        for b in self.blocks:
            if b.id == block_id:
                merged_meta = dict(b.meta)
                if "meta" in updates and updates["meta"]:
                    for k, v in updates["meta"].items():
                        if v is None:
                            merged_meta.pop(k, None)
                        else:
                            merged_meta[k] = v
                new_blocks.append(Block(
                    id=b.id,
                    name=updates.get("name", b.name),
                    prompt=updates.get("prompt", b.prompt),
                    model=updates.get("model", b.model),
                    max_tokens=updates.get("max_tokens", b.max_tokens),
                    temperature=updates.get("temperature", b.temperature),
                    meta=merged_meta,
                ))
            else:
                new_blocks.append(b)
        return AgentSpec(
            agent_id=self.agent_id,
            archetype=self.archetype,
            task_description=self.task_description,
            blocks=new_blocks,
            tools=list(self.tools),
            meta=dict(self.meta),
        )

    def insert_after(self, block_id: str, new_block: Block) -> AgentSpec:
        """Insert a new block after the one with `block_id`. Used by critic-insert."""
        out: list[Block] = []
        for b in self.blocks:
            out.append(b)
            if b.id == block_id:
                out.append(new_block)
        return AgentSpec(
            agent_id=self.agent_id,
            archetype=self.archetype,
            task_description=self.task_description,
            blocks=out,
            tools=list(self.tools),
            meta=dict(self.meta),
        )

    def insert_before(self, block_id: str, new_block: Block) -> AgentSpec:
        out: list[Block] = []
        for b in self.blocks:
            if b.id == block_id:
                out.append(new_block)
            out.append(b)
        return AgentSpec(
            agent_id=self.agent_id,
            archetype=self.archetype,
            task_description=self.task_description,
            blocks=out,
            tools=list(self.tools),
            meta=dict(self.meta),
        )


@dataclass
class TraceStep:
    """One block's execution record within a single agent run."""

    block_id: str
    block_name: str
    input_summary: str
    output: str
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0      # NEW — provider thinking tokens
    latency_ms: int = 0            # NEW — wall-clock ms for this block
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Trace:
    """Full record of one agent run on one input. Consumed by rubric + diagnose."""

    agent_id: str
    input: dict[str, Any]
    steps: list[TraceStep] = field(default_factory=list)
    final_output: str = ""
    passed: bool | None = None        # set by evaluators when ground truth exists
    score: float | None = None        # set by rubric eval
    meta: dict[str, Any] = field(default_factory=dict)


class AgentRunner(Protocol):
    """A callable that takes an AgentSpec + input row and returns a Trace."""

    async def __call__(self, spec: AgentSpec, input_row: dict[str, Any]) -> Trace: ...


# Registry — mapping archetype or agent_id to its runner implementation.
_RUNNERS: dict[str, AgentRunner] = {}


def register_runner(agent_id: str) -> Callable[[AgentRunner], AgentRunner]:
    """Decorator: register a runner under an agent_id (e.g. 'humor')."""

    def wrap(fn: AgentRunner) -> AgentRunner:
        _RUNNERS[agent_id] = fn
        return fn

    return wrap


def get_runner(agent_id: str) -> AgentRunner:
    if agent_id not in _RUNNERS:
        raise KeyError(f"no runner registered for agent_id='{agent_id}'. Known: {list(_RUNNERS)}")
    return _RUNNERS[agent_id]
