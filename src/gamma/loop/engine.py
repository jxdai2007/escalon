"""Autoresearch loop engine. Spec §2.

Pluggable side effects (eval, diagnose, meta_select, apply_strategy) are passed in
so the engine stays unit-testable. Production wires these to real implementations.
"""

from __future__ import annotations

import json as _json
import random as _random
import sqlite3
from collections.abc import Awaitable, Callable
from uuid import uuid4

from ..agents.base import AgentSpec, Trace
from ..api.models import Diagnosis, StrategyPick
from .config import AgentVersion, LoopConfig, LoopResult
from .cost_meter import CostMeter
from .errors import BuildError
from .events import EventEmitter
from .lineage import LineageNode, LineageTree
from .spot_check import spot_check_ok
from .state import LoopState, measure_noise_floor

EvalFn = Callable[[AgentSpec, list[dict]], Awaitable[tuple[list[Trace], float]]]
DiagnoseFn = Callable[[AgentVersion, list[Trace]], Awaitable[Diagnosis]]
MetaSelectFn = Callable[..., Awaitable[StrategyPick | None]]
ApplyStrategyFn = Callable[[AgentVersion, StrategyPick, list[Trace], dict], Awaitable[AgentVersion]]


async def run_loop(
    cfg: LoopConfig,
    *,
    eval_fn: EvalFn,
    diagnose_fn: DiagnoseFn,
    meta_select_fn: MetaSelectFn,
    apply_strategy_fn: ApplyStrategyFn,
    emitter: EventEmitter | None = None,
    conn: sqlite3.Connection | None = None,
    cost_meter: CostMeter | None = None,
    loop_id: str | None = None,
    evaluator=None,
) -> LoopResult:
    if loop_id is None:
        loop_id = uuid4().hex
        _loop_row_preexisting = False
    else:
        _loop_row_preexisting = True
    state = LoopState(loop_id=loop_id)
    if cost_meter is not None:
        state.cost_meter = cost_meter         # use caller-provided meter

    # Persistence wiring (optional) — §7
    def _persist_event(event):
        if conn is not None:
            from .storage import insert_event
            insert_event(conn, event)

    def _persist_node(node: LineageNode) -> None:
        if conn is not None:
            from .storage import insert_lineage_node
            insert_lineage_node(
                conn, loop_id=loop_id, node_id=node.id,
                parent_id=node.parent_id,
                version_json=node.version.model_dump_json(),
                score=node.score, delta_from_parent=node.delta_from_parent,
                strategy=node.strategy or None, target=node.target or None,
                rationale=node.rationale or None, source=node.source,
                failure_reason=node.failure_reason,
                accepted=1 if node.accepted else 0, layer=node.layer,
                diff_json=_json.dumps(node.diff_from_parent),
                per_criterion_json=_json.dumps(node.per_criterion_scores),
            )

    def _finalize(reason: str) -> LoopResult:
        if conn is not None:
            from .storage import set_loop_halted
            set_loop_halted(conn, loop_id=loop_id, halt_reason=reason)
        return LoopResult(
            loop_id=loop_id, current_best=current_best,
            iterations=state.iter_n, total_cost_usd=state.total_cost,
            halt_reason=reason,
        )

    if conn is not None and not _loop_row_preexisting:
        from .storage import insert_loop
        insert_loop(
            conn, loop_id=loop_id, agent_id=cfg.agent.spec.agent_id,
            mode=cfg.mode, budget_json=cfg.budget.model_dump_json(),
            continues_from_loop_id=None,
        )

    emit = emitter if emitter is not None else EventEmitter(loop_id=loop_id, on_emit=_persist_event)

    async def _collect_eval_metadata(spec, traces: list) -> tuple[dict, dict]:
        """Call evaluator.score() per trace to collect per_criterion + eval_metadata.

        Returns (per_criterion_agg, eval_metadata_last).  No-ops if evaluator is None
        or scoring fails — eval_fn results are authoritative; this is additive only.
        """
        if evaluator is None or not traces:
            return {}, {}
        per_item_results = []
        rubric = getattr(cfg, "rubric", {})
        for trace in traces:
            try:
                result = await evaluator.score(
                    trace, rubric, ideal_output=trace.input.get("ideal_output") if isinstance(trace.input, dict) else None
                )
                per_item_results.append(result)
            except Exception:  # noqa: BLE001
                pass
        if not per_item_results:
            return {}, {}
        keys = {k for r in per_item_results for k in r.per_criterion}
        per_criterion = {
            k: sum(r.per_criterion.get(k, 0.0) for r in per_item_results) / len(per_item_results)
            for k in keys
        }
        eval_metadata = per_item_results[-1].metadata if per_item_results else {}
        return per_criterion, eval_metadata

    # Noise floor: re-eval baseline 3× (Spec §6.1)
    async def eval_baseline_once() -> float:
        _, s = await eval_fn(cfg.agent.spec, cfg.eval_batch)
        return s

    baseline_mean, baseline_sigma = await measure_noise_floor(eval_baseline_once, runs=3)
    state.baseline_sigma = baseline_sigma
    cfg.agent.score = baseline_mean
    lineage = LineageTree.from_root(cfg.agent, loop_id=loop_id)
    _persist_node(lineage.nodes[cfg.agent.id])
    emit.emit("baseline_scored", {
        "score": baseline_mean, "noise_sigma": baseline_sigma, "per_criterion": {},
    })

    current_best = cfg.agent

    while not state.halt_requested:
        exhausted, reason = cfg.budget.exhausted(state)
        if exhausted:
            return _finalize(reason)

        state.iter_n += 1
        parent = current_best
        emit.emit("iteration_start", {"iter": state.iter_n, "parent_version_id": parent.id})

        diagnosis = await diagnose_fn(parent, lineage.traces_of(parent))
        emit.emit("diagnosis_done", diagnosis.model_dump())

        parent_node = lineage.nodes[parent.id]
        pick = await meta_select_fn(
            arch=parent.arch_profile,
            diagnosis=diagnosis,
            rubric=cfg.rubric,
            library=cfg.strategy_library,
            local_history=lineage.failures_for(parent_node),
        )
        if pick is None:
            state.plateau_counter += 1
            continue
        emit.emit("strategy_picked", {
            "strategy": pick.strategy, "target": pick.target,
            "rationale": pick.rationale, "expected_gain": pick.expected_gain,
            "source": "auto",
        })

        try:
            variant = await apply_strategy_fn(
                parent, pick,
                lineage.worst_traces_of(parent, k=5),
                cfg.rubric,
            )
        except BuildError as e:
            emit.emit("variant_build_failed", {"strategy": pick.strategy, "error": str(e)})
            state.plateau_counter += 1
            continue

        if lineage.has_canonical(variant):
            emit.emit("variant_rejected", {
                "version_id": variant.id, "reason": "duplicate", "failing_examples": [],
            })
            continue
        emit.emit("variant_built", {"version_id": variant.id, "diff": {}})

        traces_v, score_v = await eval_fn(variant.spec, cfg.eval_batch)
        variant.score = score_v
        delta = score_v - current_best.score
        per_criterion_v, eval_metadata_v = await _collect_eval_metadata(variant.spec, traces_v)
        emit.emit("variant_scored", {
            "version_id": variant.id, "score": score_v, "delta": delta,
            "per_criterion": per_criterion_v,
        })

        lineage.add(
            variant=variant, parent=parent_node, score=score_v, traces=traces_v,
            pick_strategy=pick.strategy, pick_target=pick.target,
            rationale=pick.rationale, source="auto", delta=delta,
            per_criterion=per_criterion_v,
            eval_metadata=eval_metadata_v,
        )

        if delta > cfg.accept_threshold:
            # §6.5: regression spot-check on up to 5 random samples
            _samples = _random.sample(cfg.eval_batch, k=min(5, len(cfg.eval_batch)))

            async def _eval_one_sample(sample: dict) -> float:
                _, s = await eval_fn(variant.spec, [sample])
                return s

            _ok, _reason = await spot_check_ok(
                samples=_samples,
                claimed_score=score_v,
                eval_sample=_eval_one_sample,
                noise_sigma=state.baseline_sigma,
            )
            if not _ok:
                emit.emit("regression_detected", {
                    "node_id": variant.id, "rollback_reason": _reason,
                })
                state.plateau_counter += 1
                continue      # skip accept path — variant not promoted

            current_best = variant
            lineage.advance_spine(variant.id)
            state.plateau_counter = 0
            _persist_node(lineage.nodes[variant.id])  # final state — accepted, layer+1
            emit.emit("variant_accepted", {
                "new_best_id": variant.id, "new_layer": lineage.nodes[variant.id].layer,
            })
            emit.emit("layer_advanced", {
                "new_layer": lineage.nodes[variant.id].layer,
                "new_best_id": variant.id,
                "spine_path": list(lineage.accepted_spine),
            })
        else:
            _persist_node(lineage.nodes[variant.id])  # final state — rejected
            emit.emit("variant_rejected", {
                "version_id": variant.id,
                "reason": f"delta={delta:.3f} below threshold",
                "failing_examples": [],
            })
            emit.emit("failure_logged", {
                "node_id": variant.id,
                "reason": f"delta={delta:.3f}",
                "criteria_scores": {},
            })
            state.plateau_counter += 1

    return _finalize("user")
