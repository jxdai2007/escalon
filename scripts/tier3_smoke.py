"""Tier 3 — full 20-sample run on all 3 reference agents.

Cost estimate: ~$3-5 (see scripts/tier2_smoke.py notes, scaled 4x).
Stubs diagnosis; tournament + judge panel not yet wired into scoring.

Differences from tier2_smoke.py:
  - n=20 (was 5)
  - max_picks=2 (same; bump to 3 later if cost allows)
  - concurrency=4 (was 3); bump cautiously to avoid OpenRouter rate limits
  - richer results JSON for demo analysis
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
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
from escalon.orchestrator.scores import score_ground_truth, score_via_rubric

N_SAMPLES = 20
MAX_PICKS = 2
CONCURRENCY = 4


async def run_agent(
    name: str,
    build_spec,
    load_fn,
    data_path: str,
    stub_diagnosis: Diagnosis,
    has_ground_truth: bool,
    has_multi_hop: bool,
    score_fn,
    n: int = N_SAMPLES,
) -> dict:
    t0 = time.time()
    print(f"\n{'=' * 72}\nAGENT: {name}  n={n}\n{'=' * 72}")
    spec = build_spec()
    rows = load_fn(data_path)[:n]
    print(f"rows: {len(rows)}")

    arch = await introspect(spec)
    task_props = infer_task_properties(
        task_description=spec.task_description,
        archetype=arch.archetype,
        num_blocks=arch.num_blocks,
        has_ground_truth=has_ground_truth,
        has_multi_hop=has_multi_hop,
    )
    print(f"archetype={arch.archetype}  task_props={sorted(task_props)}")

    rubric = FALLBACK_RUBRICS[name]
    picks_resp = await select_strategies(
        arch=arch,
        diagnosis=stub_diagnosis,
        rubric=rubric,
        task_properties=task_props,
        max_picks=MAX_PICKS,
    )
    print(f"picks: {[(p.strategy, p.target) for p in picks_resp.picks]}")

    if not picks_resp.picks:
        return {"agent": name, "status": "no_picks"}

    outcome = await run_optimization(
        spec, picks_resp.picks, rows, score_fn=score_fn, concurrency=CONCURRENCY,
    )
    elapsed = time.time() - t0
    print(f"  baseline  mean={outcome.baseline.mean_score:.3f}")
    for v in outcome.variants:
        err = f"  ERROR={v.error[:80]}" if v.error else ""
        print(
            f"  {v.pick.strategy:<18} mean={v.mean_score:.3f}  "
            f"delta={v.delta:+.3f}{err}"
        )
    status_line = f"  -> status={outcome.status}"
    if outcome.winner is not None:
        status_line += f"  winner={outcome.winner.pick.strategy} (+{outcome.winner.delta:.3f})"
    print(status_line + f"  [{elapsed:.1f}s]")

    return {
        "agent": name,
        "archetype": arch.archetype,
        "n": n,
        "task_props": sorted(task_props),
        "picks": [
            {"strategy": p.strategy, "target": p.target,
             "expected_gain": p.expected_gain, "rationale": p.rationale[:240]}
            for p in picks_resp.picks
        ],
        "selector_reasoning": picks_resp.selector_reasoning[:480],
        "baseline": {
            "mean": outcome.baseline.mean_score,
            "scores": outcome.baseline.scores,
            "outputs": [t.final_output[:200] for t in outcome.baseline.traces],
            "passed": [t.passed for t in outcome.baseline.traces],
        },
        "variants": [
            {
                "strategy": v.pick.strategy,
                "target": v.pick.target,
                "mean": v.mean_score,
                "delta": v.delta,
                "scores": v.scores,
                "outputs": [t.final_output[:200] for t in v.traces],
                "passed": [t.passed for t in v.traces],
                "error": v.error,
            }
            for v in outcome.variants
        ],
        "winner": outcome.winner.pick.strategy if outcome.winner else None,
        "status": outcome.status,
        "elapsed_s": round(elapsed, 1),
    }


async def main() -> int:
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

    humor_score = score_via_rubric(FALLBACK_RUBRICS["humor"])

    t_all = time.time()
    results = []
    results.append(await run_agent(
        "humor", build_humor_spec, load_humor, "data/humor_nyer.jsonl",
        humor_diag, has_ground_truth=False, has_multi_hop=False,
        score_fn=humor_score,
    ))
    results.append(await run_agent(
        "coder", build_coder_spec, load_coder, "data/humaneval.jsonl",
        coder_diag, has_ground_truth=True, has_multi_hop=False,
        score_fn=score_ground_truth,
    ))
    results.append(await run_agent(
        "rag", build_rag_spec, load_rag, "data/hotpotqa.jsonl",
        rag_diag, has_ground_truth=True, has_multi_hop=True,
        score_fn=score_ground_truth,
    ))

    total_elapsed = time.time() - t_all

    out_path = Path("runs/tier3_smoke.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as f:
        json.dump({"elapsed_s": round(total_elapsed, 1), "results": results}, f, indent=2)
    print(f"\nsaved to {out_path}   total elapsed {total_elapsed:.1f}s")

    print("\n" + "=" * 72)
    print("SUMMARY")
    print("=" * 72)
    for r in results:
        if r.get("status") == "no_picks":
            print(f"  {r['agent']:<6}: no picks")
            continue
        w = r.get("winner") or "-"
        deltas = ", ".join(f"{v['strategy']}({v['delta']:+.3f})" for v in r["variants"])
        print(f"  {r['agent']:<6}  baseline={r['baseline']['mean']:.3f}  "
              f"status={r['status']}  winner={w}  [{deltas}]")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
