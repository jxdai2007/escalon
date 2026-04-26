"""Tier 1 integration smoke — 1 sample per agent, ~$0.50 total spend.

Runs the full escalon pipeline: introspect → select → orchestrate → report.
Stubs the diagnosis layer (no SBC trajectory LLM calls) to keep cost tiny.
Goal: verify end-to-end wiring, not measure real deltas.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv("/Users/jollenshoulddai/Desktop/escalon/.env")

from escalon.agents.humor_captioner import build_spec as build_humor_spec
from escalon.agents.humor_captioner import load_batch as load_humor
from escalon.agents.multi_agent_coder import build_spec as build_coder_spec
from escalon.agents.multi_agent_coder import load_batch as load_coder
from escalon.agents.react_rag import build_spec as build_rag_spec
from escalon.agents.react_rag import load_batch as load_rag
from escalon.api.models import BlockBlame, Diagnosis, FailureMode
from escalon.eval.rubric import FALLBACK_RUBRICS
from escalon.introspect.introspector import introspect
from escalon.introspect.rules import infer_task_properties
from escalon.introspect.selector import select_strategies
from escalon.orchestrator.runner import run_optimization
from escalon.orchestrator.scores import score_ground_truth


async def run_agent(
    name: str,
    build_spec,
    load_fn,
    data_path: str,
    stub_diagnosis: Diagnosis,
    has_ground_truth: bool,
    has_multi_hop: bool,
    n: int = 1,
) -> dict:
    print(f"\n{'=' * 60}\nAGENT: {name}\n{'=' * 60}")
    spec = build_spec()
    rows = load_fn(data_path)[:n]
    print(f"loaded {len(rows)} sample(s)")

    arch = await introspect(spec)
    print(f"archetype: {arch.archetype}, num_blocks: {arch.num_blocks}, num_tools: {arch.num_tools}")

    task_props = infer_task_properties(
        task_description=spec.task_description,
        archetype=arch.archetype,
        num_blocks=arch.num_blocks,
        has_ground_truth=has_ground_truth,
        has_multi_hop=has_multi_hop,
    )
    print(f"task_properties: {sorted(task_props)}")

    rubric = FALLBACK_RUBRICS[name]
    picks_resp = await select_strategies(
        arch=arch,
        diagnosis=stub_diagnosis,
        rubric=rubric,
        task_properties=task_props,
        max_picks=2,
    )
    print(f"selector picks ({len(picks_resp.picks)}):")
    for p in picks_resp.picks:
        print(f"  - {p.strategy} -> {p.target} (exp_gain {p.expected_gain:.2f})")
    print(f"reasoning: {picks_resp.selector_reasoning[:160]}")

    if not picks_resp.picks:
        print("no picks — skipping optimization")
        return {"agent": name, "status": "no_picks"}

    outcome = await run_optimization(
        spec, picks_resp.picks, rows, score_fn=score_ground_truth, concurrency=2,
    )
    print(f"\nstatus: {outcome.status}  baseline_mean: {outcome.baseline.mean_score:.2f}")
    for v in outcome.variants:
        err = f"  ERROR={v.error}" if v.error else ""
        print(
            f"  variant [{v.pick.strategy}->{v.pick.target}] "
            f"score={v.mean_score:.2f} delta={v.delta:+.2f}{err}"
        )
    if outcome.winner is not None:
        print(f"WINNER: {outcome.winner.pick.strategy} (+{outcome.winner.delta:.2f})")

    baseline_out = outcome.baseline.traces[0].final_output[:160] if outcome.baseline.traces else ""
    return {
        "agent": name,
        "archetype": arch.archetype,
        "task_props": sorted(task_props),
        "picks": [
            {"strategy": p.strategy, "target": p.target, "expected_gain": p.expected_gain}
            for p in picks_resp.picks
        ],
        "selector_reasoning": picks_resp.selector_reasoning[:240],
        "baseline_score": outcome.baseline.mean_score,
        "baseline_output_preview": baseline_out,
        "variants": [
            {
                "strategy": v.pick.strategy,
                "target": v.pick.target,
                "score": v.mean_score,
                "delta": v.delta,
                "error": v.error,
                "final_output": v.traces[0].final_output[:160] if v.traces else "",
            }
            for v in outcome.variants
        ],
        "winner": outcome.winner.pick.strategy if outcome.winner else None,
        "status": outcome.status,
    }


async def main() -> int:
    # Stub diagnoses reflect the SBC failure modes DESIGN App G maps to each agent.
    humor_diag = Diagnosis(
        failure_modes=[
            FailureMode(component="captioner", symptom="RF-13 Anchoring bias",
                         severity="medium", evidence=["first-idea fixation"]),
            FailureMode(component="captioner", symptom="RF-08 Evidential insufficiency",
                         severity="low", evidence=["no critique loop"]),
        ],
        block_blame=[BlockBlame(block_id="captioner", rank_share=1.0)],
        root_cause="single-block agent, no critique or aggregation (stub)",
    )
    coder_diag = Diagnosis(
        failure_modes=[
            FailureMode(component="coder", symptom="RF-15 Internal contradiction",
                         severity="medium", evidence=["plan vs code mismatch"]),
            FailureMode(component="planner", symptom="RF-13 Anchoring bias",
                         severity="low", evidence=["over-committed early"]),
        ],
        block_blame=[
            BlockBlame(block_id="coder", rank_share=0.6),
            BlockBlame(block_id="planner", rank_share=0.25),
            BlockBlame(block_id="tester", rank_share=0.15),
        ],
        root_cause="coder block carries most blame (stub)",
    )
    rag_diag = Diagnosis(
        failure_modes=[
            FailureMode(component="retrieval", symptom="RF-01 Fabricated evidence",
                         severity="medium", evidence=["distractor paragraphs"]),
            FailureMode(component="planner", symptom="RF-12 Repetition/stalling",
                         severity="low", evidence=["redundant searches"]),
        ],
        block_blame=[BlockBlame(block_id="react_agent", rank_share=1.0)],
        root_cause="retrieval noise flooding context (stub)",
    )

    results = []
    results.append(await run_agent(
        "humor", build_humor_spec, load_humor, "data/humor_nyer.jsonl",
        humor_diag, has_ground_truth=False, has_multi_hop=False, n=1,
    ))
    results.append(await run_agent(
        "coder", build_coder_spec, load_coder, "data/humaneval.jsonl",
        coder_diag, has_ground_truth=True, has_multi_hop=False, n=1,
    ))
    results.append(await run_agent(
        "rag", build_rag_spec, load_rag, "data/hotpotqa.jsonl",
        rag_diag, has_ground_truth=True, has_multi_hop=True, n=1,
    ))

    out_path = Path("runs/tier1_smoke.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as f:
        json.dump(results, f, indent=2)
    print(f"\nsaved to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
