"""Mock pipeline plug-fns for run_loop — no LLM calls.

Used by both:
- the FastAPI background mock runner (escalon.loop.background._run_mock_pipeline)
- the CLI default mode (escalon.cli._cmd_run)
"""

from __future__ import annotations

from typing import Any

from ..agents.base import AgentSpec, Trace
from ..api.models import Diagnosis, StrategyPick
from .config import AgentVersion


def make_mock_fns(spec: AgentSpec):
    """Return (eval_fn, diagnose_fn, pick_fn, apply_fn) closures bound to spec."""

    async def fake_eval(spec_in: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        score = min(0.45 + 0.04 * len(spec_in.blocks[0].prompt), 0.9)
        return [
            Trace(agent_id=spec_in.agent_id, input=r, final_output="x", score=score)
            for r in batch
        ], score

    async def fake_diagnose(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="demo")

    async def fake_pick(**kwargs: Any) -> StrategyPick:
        target_block = spec.blocks[0].id if spec.blocks else "block0"
        return StrategyPick(
            strategy="prompt-rewrite", target=target_block,
            expected_gain=0.05, rationale="demo iteration",
        )

    async def fake_apply(
        agent: AgentVersion,
        pick: StrategyPick,
        failure_examples: list[Trace],
        rubric: Any,
    ) -> AgentVersion:
        target = pick.target or agent.spec.blocks[0].id
        new_spec = agent.spec.with_block(
            target, prompt=agent.spec.blocks[0].prompt + "+",
        )
        return AgentVersion(
            id=f"{agent.id}+",
            spec=new_spec, score=0.0, layer=0,
        )

    return fake_eval, fake_diagnose, fake_pick, fake_apply
