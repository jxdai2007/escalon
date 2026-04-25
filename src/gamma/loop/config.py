"""Loop configuration + Pydantic models. Spec §1, §4."""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel, Field

from ..agents.base import AgentSpec
from ..api.models import PipelineModels


class _StateLike(Protocol):
    """Protocol for state interface used by Budget.exhausted()."""

    iter_n: int
    total_cost: float
    plateau_counter: int

    def elapsed(self) -> float: ...


class Budget(BaseModel):
    """Multi-dimensional budget. See spec §4."""

    max_iterations: int | None = None
    max_cost_usd: float | None = None
    max_wall_seconds: int | None = None
    plateau_patience: int | None = 3
    discovery_interval_layers: int | None = 3
    """Run D2 discovery every Nth layer. None or 0 disables. Spec §4.10."""

    def exhausted(self, state: _StateLike) -> tuple[bool, str]:
        """Return (is_exhausted, reason). `state` must expose iter_n, total_cost, elapsed(), plateau_counter."""
        if self.max_iterations is not None and state.iter_n >= self.max_iterations:
            return True, "budget_iter"
        if self.max_cost_usd is not None and state.total_cost >= self.max_cost_usd:
            return True, "budget_cost"
        if self.max_wall_seconds is not None and state.elapsed() >= self.max_wall_seconds:
            return True, "budget_wall"
        if self.plateau_patience is not None and state.plateau_counter >= self.plateau_patience:
            return True, "plateau"
        return False, ""


LoopMode = Literal["one_shot", "continuous"]
HaltReason = Literal[
    "budget_iter",
    "budget_cost",
    "budget_wall",
    "plateau",
    "user",
    "evaluator_unreliable",
    "agent_broken",
    "cost_volatile",
    "absolute_cap",
    "missing_api_key",
    "network_error",
]


class AgentVersion(BaseModel):
    """Versioned wrapper around an AgentSpec. Identity = id (hash). Score is mutable."""

    id: str
    spec: AgentSpec
    score: float = 0.0
    layer: int = 0
    arch_profile: dict | None = None

    model_config = {"arbitrary_types_allowed": True}


class UserDirective(BaseModel):
    """User-submitted steering input. Spec §2."""

    id: str = ""
    kind: Literal["try_strategy", "retry_node", "custom_strategy", "halt"]
    strategy: str | None = None
    target: str | None = None
    from_node: str | None = None
    custom_code: str | None = None
    nl_instruction: str | None = None


class LoopConfig(BaseModel):
    """Inputs to run_loop(). Spec §1."""

    agent: AgentVersion
    eval_batch: list[dict]
    rubric: dict
    strategy_library: list[str]
    mode: LoopMode = "one_shot"
    budget: Budget = Field(default_factory=Budget)
    accept_threshold: float = 0.01
    models: PipelineModels = Field(default_factory=PipelineModels)
    evaluator: str | dict = "rubric"

    model_config = {"arbitrary_types_allowed": True}


class LoopResult(BaseModel):
    """Terminal output of run_loop(). Spec §1."""

    loop_id: str
    current_best: AgentVersion
    iterations: int
    total_cost_usd: float
    halt_reason: HaltReason
