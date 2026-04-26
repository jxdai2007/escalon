"""Tests for Budget exhaustion logic. Spec §4."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from escalon.agents.base import AgentSpec, Block
from escalon.loop.config import (
    AgentVersion,
    Budget,
    LoopConfig,
    LoopResult,
    UserDirective,
)


def _state(iter_n=0, total_cost=0.0, started_seconds_ago=0, plateau_counter=0):
    """Minimal stand-in for LoopState used by Budget.exhausted()."""

    class S:
        def __init__(self):
            self.iter_n = iter_n
            self.total_cost = total_cost
            self._started = datetime.now(UTC) - timedelta(seconds=started_seconds_ago)
            self.plateau_counter = plateau_counter

        def elapsed(self) -> float:
            return (datetime.now(UTC) - self._started).total_seconds()

    return S()


def test_budget_no_caps_never_exhausted():
    b = Budget()
    assert b.exhausted(_state()) == (False, "")


def test_budget_iter_cap():
    b = Budget(max_iterations=5)
    assert b.exhausted(_state(iter_n=4)) == (False, "")
    assert b.exhausted(_state(iter_n=5)) == (True, "budget_iter")


def test_budget_cost_cap():
    b = Budget(max_cost_usd=1.0)
    assert b.exhausted(_state(total_cost=0.99)) == (False, "")
    assert b.exhausted(_state(total_cost=1.0)) == (True, "budget_cost")


def test_budget_wall_cap():
    b = Budget(max_wall_seconds=10)
    assert b.exhausted(_state(started_seconds_ago=9))[0] is False
    assert b.exhausted(_state(started_seconds_ago=11)) == (True, "budget_wall")


def test_budget_plateau():
    b = Budget(plateau_patience=3)
    assert b.exhausted(_state(plateau_counter=2)) == (False, "")
    assert b.exhausted(_state(plateau_counter=3)) == (True, "plateau")


def test_budget_plateau_disabled_when_none():
    b = Budget(plateau_patience=None)
    assert b.exhausted(_state(plateau_counter=999)) == (False, "")


def _sample_spec() -> AgentSpec:
    return AgentSpec(
        agent_id="humor",
        archetype="solo",
        task_description="funny captions",
        blocks=[Block(id="b0", name="cap", prompt="be funny", model="m")],
    )


def test_agent_version_wraps_spec_with_id_and_score():
    av = AgentVersion(id="v0", spec=_sample_spec(), score=0.0, layer=0)
    assert av.id == "v0"
    assert av.spec.agent_id == "humor"
    assert av.score == 0.0
    assert av.layer == 0


def test_loop_config_minimal():
    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_sample_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c1", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget={"max_iterations": 5},
    )
    assert cfg.mode == "one_shot"
    assert cfg.accept_threshold == 0.01


def test_user_directive_kinds():
    d = UserDirective(kind="try_strategy", strategy="prompt-rewrite", target="b0")
    assert d.kind == "try_strategy"
    assert d.strategy == "prompt-rewrite"


def test_loop_result_shape():
    av = AgentVersion(id="v0", spec=_sample_spec(), score=0.5, layer=0)
    res = LoopResult(
        loop_id="L", current_best=av, iterations=3,
        total_cost_usd=0.12, halt_reason="budget_iter",
    )
    assert res.halt_reason == "budget_iter"
