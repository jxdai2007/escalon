"""Strategy interface. DESIGN §5.7.

Every strategy is a module with a uniform async `apply` entry point:

    async def apply(
        agent: AgentSpec,
        target: str,
        failure_examples: list[Trace],
    ) -> AgentSpec

It returns a *new* AgentSpec (no mutation of the input). Strategies compose by
chaining: `apply` output feeds the next strategy's input.

Representation choices (how each strategy encodes its behaviour in AgentSpec):

| Strategy         | Mutation                                                            |
|------------------|---------------------------------------------------------------------|
| prompt-rewrite   | `with_block(target, prompt=new_prompt)`                             |
| critic-insert    | `insert_after(target, Block(..., meta={"is_critic": True}))`        |
| self-consistency | `with_block(target, meta={"self_consistency_n": N})`                |
| self-refine      | `with_block(target, meta={"self_refine_max_iters": N, ...})`        |
| context-compress | `insert_before(target, Block(..., meta={"is_summarizer": True}))`   |

Runners interpret the meta flags at execution time — see DESIGN §5.8.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from ..agents.base import AgentSpec, Trace

Strategy = Callable[[AgentSpec, str, list[Trace]], Awaitable[AgentSpec]]


_REGISTRY: dict[str, Strategy] = {}


def register(name: str) -> Callable[[Strategy], Strategy]:
    """Decorator — register a strategy under a canonical name.

    Use the names that appear in the FORBIDDEN table and meta-selector catalog:
      prompt-rewrite | critic-insert | self-consistency | self-refine | context-compress
    """

    def wrap(fn: Strategy) -> Strategy:
        _REGISTRY[name] = fn
        return fn

    return wrap


def get(name: str) -> Strategy:
    if name not in _REGISTRY:
        raise KeyError(f"no strategy registered as {name!r}. Known: {sorted(_REGISTRY)}")
    return _REGISTRY[name]


def all_names() -> list[str]:
    return sorted(_REGISTRY)
