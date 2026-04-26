"""Bridge between loop's AgentVersion and the existing callable-strategy registry.

The existing `escalon.strategies.base` uses `Callable[[AgentSpec, str, list[Trace]], AgentSpec]`.
The loop speaks AgentVersion. This adapter unwraps, calls, and re-wraps.
"""

from __future__ import annotations

import time
from hashlib import sha256
from typing import TYPE_CHECKING, Any

from ..agents.base import Trace
from ..api.models import StrategyPick
from ..strategies import base as strategy_base
from .config import AgentVersion
from .errors import BuildError

if TYPE_CHECKING:
    from ..api.models import ComposedPick


def _new_version_id(parent_id: str, strategy: str, target: str) -> str:
    seed = f"{parent_id}|{strategy}|{target}|{time.time_ns()}"
    return sha256(seed.encode()).hexdigest()[:16]


async def apply_strategy(
    *,
    agent: AgentVersion,
    pick: StrategyPick,
    failure_examples: list[Trace],
    rubric: Any,
) -> AgentVersion:
    """Run the registered strategy, return a new AgentVersion wrapping the output spec."""
    try:
        fn = strategy_base.get(pick.strategy)
    except KeyError as e:
        raise BuildError("invalid_target", str(e)) from e
    try:
        new_spec = await fn(agent.spec, pick.target, failure_examples)
    except BuildError:
        raise
    except Exception as e:  # noqa: BLE001
        raise BuildError("execution_failed", f"{type(e).__name__}: {e}") from e
    return AgentVersion(
        id=_new_version_id(agent.id, pick.strategy, pick.target),
        spec=new_spec, score=0.0, layer=0,
    )


async def apply_composed(
    *,
    agent: AgentVersion,
    pick: "ComposedPick",  # forward ref to avoid circular import
    failure_examples: list[Trace],
    rubric: Any,
) -> AgentVersion:
    """Apply each AtomicMove in the plan sequentially, mutating the running spec."""
    from ..api.models import ComposedPick as _CP  # noqa: F401  — runtime import

    current_spec = agent.spec
    parent_id = agent.id
    plan_summary = []
    for move in pick.plan:
        try:
            fn = strategy_base.get(move.strategy)
        except KeyError as e:
            raise BuildError("invalid_target", str(e)) from e

        # Apply hyperparams onto the target block's meta BEFORE the strategy fn runs
        # so strategies that read `block.meta` (e.g. self_consistency_n) pick up the value.
        if move.hyperparams:
            current_spec = current_spec.with_block(
                move.target, meta=dict(move.hyperparams),
            )

        try:
            current_spec = await fn(current_spec, move.target, failure_examples)
        except BuildError:
            raise
        except Exception as e:  # noqa: BLE001
            raise BuildError("execution_failed", f"{type(e).__name__}: {e}") from e

        plan_summary.append(f"{move.strategy}({move.target})")

    return AgentVersion(
        id=_new_version_id(parent_id, "+".join(plan_summary), pick.plan[-1].target),
        spec=current_spec, score=0.0, layer=0,
    )
