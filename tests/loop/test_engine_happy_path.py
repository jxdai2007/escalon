"""End-to-end happy-path test for run_loop. Spec §2."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop


def _spec() -> AgentSpec:
    return AgentSpec(
        agent_id="test",
        archetype="solo",
        task_description="t",
        blocks=[Block(id="b0", name="n", prompt="orig", model="m")],
    )


@pytest.mark.asyncio
async def test_one_shot_improving_run():
    """Each iter, strategy rewrites prompt; score increases monotonically."""

    async def fake_eval(spec: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        score = min(0.5 + 0.05 * len(spec.blocks[0].prompt) / 10, 0.95)
        traces = [
            Trace(agent_id=spec.agent_id, input=r, final_output="x", score=score)
            for r in batch
        ]
        return traces, score

    async def fake_diagnose(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="weak prompt")

    async def fake_pick(**kwargs) -> StrategyPick:
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.05, rationale="r")

    async def fake_apply(
        agent: AgentVersion, pick: StrategyPick, failure_examples: list[Trace], rubric: dict,
    ) -> AgentVersion:
        new_prompt = agent.spec.blocks[0].prompt + "+"
        new_spec = agent.spec.with_block("b0", prompt=new_prompt)
        new_id = f"v{len(new_prompt)}"
        return AgentVersion(id=new_id, spec=new_spec, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}, {"input": "y"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=3, plateau_patience=None),
    )
    result = await run_loop(
        cfg,
        eval_fn=fake_eval,
        diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick,
        apply_strategy_fn=fake_apply,
    )
    assert result.halt_reason == "budget_iter"
    assert result.iterations == 3
    assert result.current_best.score > 0.50
