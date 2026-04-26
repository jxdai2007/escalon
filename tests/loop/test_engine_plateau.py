"""Engine plateau halting. Spec §4."""

from __future__ import annotations

import pytest

from escalon.agents.base import AgentSpec, Block, Trace
from escalon.api.models import Diagnosis, StrategyPick
from escalon.loop.config import AgentVersion, Budget, LoopConfig
from escalon.loop.engine import run_loop


def _spec():
    return AgentSpec(
        agent_id="t", archetype="solo", task_description="t",
        blocks=[Block(id="b0", name="n", prompt="p", model="m")],
    )


@pytest.mark.asyncio
async def test_plateau_halts_after_n_rejects():
    async def fake_eval(spec, batch):
        score = 0.50 if spec.blocks[0].prompt == "p" else 0.49
        traces = [Trace(agent_id="t", input=r, final_output="x", score=score) for r in batch]
        return traces, score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    call = {"n": 0}

    async def fake_pick(**kwargs):
        call["n"] += 1
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.01, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        new_prompt = agent.spec.blocks[0].prompt + str(call["n"])
        new_spec = agent.spec.with_block("b0", prompt=new_prompt)
        return AgentVersion(id=f"v{call['n']}", spec=new_spec, score=0.0, layer=0)

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=100, plateau_patience=2),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
    )
    assert result.halt_reason == "plateau"
    assert result.current_best.id == "v0"


@pytest.mark.asyncio
async def test_plateau_resets_on_accept():
    prompts_scored = {"p": 0.50, "p1": 0.49, "p2": 0.49, "p3": 0.65,
                      "p31": 0.49, "p32": 0.49, "p33": 0.49}

    async def fake_eval(spec, batch):
        score = prompts_scored.get(spec.blocks[0].prompt, 0.49)
        return [Trace(agent_id="t", input=r, final_output="x", score=score) for r in batch], score

    async def fake_diagnose(agent, traces):
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="x")

    iters = {"n": 0}

    async def fake_pick(**kwargs):
        iters["n"] += 1
        return StrategyPick(strategy="prompt-rewrite", target="b0",
                            expected_gain=0.01, rationale="r")

    async def fake_apply(agent, pick, fails, rubric):
        new_prompt = agent.spec.blocks[0].prompt + str(iters["n"])
        return AgentVersion(
            id=f"v{iters['n']}",
            spec=agent.spec.with_block("b0", prompt=new_prompt),
            score=0.0, layer=0,
        )

    cfg = LoopConfig(
        agent=AgentVersion(id="v0", spec=_spec(), score=0.0, layer=0),
        eval_batch=[{"input": "x"}],
        rubric={"criteria": [{"name": "c", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode="one_shot",
        budget=Budget(max_iterations=10, plateau_patience=3),
    )
    result = await run_loop(
        cfg, eval_fn=fake_eval, diagnose_fn=fake_diagnose,
        meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
    )
    assert result.halt_reason == "plateau"
    assert result.current_best.spec.blocks[0].prompt == "p3"
