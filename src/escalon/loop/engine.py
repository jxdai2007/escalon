"""Autoresearch loop engine. Spec §2.

Pluggable side effects (eval, diagnose, meta_select, apply_strategy) are passed in
so the engine stays unit-testable. Production wires these to real implementations.
"""

from __future__ import annotations

import asyncio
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
from .pause_registry import get_pause_event, reset_for_loop
from .spot_check import spot_check_ok
from .state import LoopState, measure_noise_floor

EvalFn = Callable[[AgentSpec, list[dict]], Awaitable[tuple[list[Trace], float]]]
DiagnoseFn = Callable[[AgentVersion, list[Trace]], Awaitable[Diagnosis]]
MetaSelectFn = Callable[..., Awaitable[StrategyPick | None]]
ApplyStrategyFn = Callable[[AgentVersion, StrategyPick, list[Trace], dict], Awaitable[AgentVersion]]


def _compute_layer_drift_signal(layer_traces: list) -> list[dict[str, float]]:
    """Build per-trace drift dicts from eval_metadata.

    Each trace's eval_metadata is expected to optionally carry both
    'per_criterion_rubric' and 'per_criterion_council' dicts. Traces missing
    either are skipped.
    """
    from ..eval.drift import compute_drift

    layer_drifts: list[dict[str, float]] = []
    for t in layer_traces:
        meta = t.get("eval_metadata") if isinstance(t, dict) else getattr(t, "eval_metadata", None)
        if not isinstance(meta, dict):
            continue
        rubric_pc = meta.get("per_criterion_rubric")
        council_pc = meta.get("per_criterion_council")
        if not (isinstance(rubric_pc, dict) and isinstance(council_pc, dict)):
            continue
        d = compute_drift(rubric_pc, council_pc)
        if d:
            layer_drifts.append(d)
    return layer_drifts


def _persist_rubric_evolution(
    conn,
    *,
    loop_id: str,
    new_rubric,
    parent_version_id: str | None,
    layer_introduced: int,
    generated_from: str,
    council_drift_summary: dict | None = None,
) -> str:
    """Persist a new rubric version to the rubric_versions table. Returns version_id."""
    import json as _json_inner
    from hashlib import sha256
    from time import time_ns
    from .storage import insert_rubric_version

    seed = f"{loop_id}|{layer_introduced}|{generated_from}|{time_ns()}"
    version_id = sha256(seed.encode()).hexdigest()[:16]
    criteria_json = _json_inner.dumps({
        "criteria": [
            {"name": c.name, "description": c.description, "weight": c.weight}
            for c in new_rubric.criteria
        ]
    })
    drift_summary_json = _json_inner.dumps(council_drift_summary) if council_drift_summary else None
    insert_rubric_version(
        conn,
        version_id=version_id,
        loop_id=loop_id,
        parent_version_id=parent_version_id,
        layer_introduced=layer_introduced,
        criteria_json=criteria_json,
        generated_from=generated_from,
        council_drift_summary_json=drift_summary_json,
    )
    return version_id


async def _propose_radical_rubric_evolution(
    *, conn, loop_id: str, cfg: LoopConfig, state: LoopState,
    lineage: LineageTree, current_best: AgentVersion, emit: EventEmitter,
) -> None:
    """Generate radical rubric proposal, persist as pending_directive, auto-pause.

    Idempotent — safe to call once per plateau. Caller marks
    state.plateau_proposal_attempted = True. Frontend reads the proposal via
    the emitted event and posts /rubric/approve or /rubric/reject.
    """
    from datetime import UTC, datetime as _dt, timedelta as _td
    from ..api.models import Rubric, RubricCriterion
    from ..eval.rubric_evolution import evolve_rubric_radical
    from .pause_registry import pause as _pause
    from .storage import set_loop_paused, set_pending_directive

    prior = cfg.rubric
    if isinstance(prior, dict) and prior.get("criteria"):
        prev_r = Rubric(criteria=[
            RubricCriterion(**c) if isinstance(c, dict) else c
            for c in prior["criteria"]
        ])
    elif isinstance(prior, Rubric):
        prev_r = prior
    else:
        prev_r = None

    if prev_r is None:
        # Nothing to evolve — bail silently
        emit.emit("rubric_evolution_failed", {"reason": "no_prior_rubric"})
        return

    # Aggregate council rationales across recent failures (last few rejected variants)
    rationales: list[str] = []
    parent_node = lineage.nodes.get(current_best.id) if hasattr(lineage, "nodes") else None
    if parent_node is not None:
        for failure in lineage.failures_for(parent_node)[:10]:
            r = failure.get("rationale") if isinstance(failure, dict) else None
            if r:
                rationales.append(str(r))

    # Read values_text from loops table for context
    values_text: str | None = None
    try:
        row = conn.execute(
            "SELECT values_text FROM loops WHERE id=?", (loop_id,)
        ).fetchone()
        if row is not None:
            values_text = row["values_text"] if hasattr(row, "keys") else row[0]
    except Exception:  # noqa: BLE001
        pass

    proposed, rationale = await evolve_rubric_radical(
        prev_rubric=prev_r, rationales=rationales, values_text=values_text,
    )

    proposal_payload = {
        "current_rubric": {
            "criteria": [
                {"name": c.name, "description": c.description, "weight": c.weight}
                for c in prev_r.criteria
            ],
        },
        "proposed_rubric": {
            "criteria": [
                {"name": c.name, "description": c.description, "weight": c.weight}
                for c in proposed.criteria
            ],
        },
        "rationale": rationale,
        "trigger": "plateau",
    }

    expires = (_dt.now(UTC) + _td(hours=24)).isoformat()
    set_pending_directive(
        conn, loop_id=loop_id, kind="rubric_proposal",
        payload_json=_json.dumps(proposal_payload), expires_at=expires,
    )
    _pause(loop_id)
    set_loop_paused(conn, loop_id=loop_id, paused=True)

    emit.emit("rubric_evolution_pending", proposal_payload)
    # Also emit loop_paused so SSE consumers know engine is gated
    emit.emit("loop_paused", {"by": "engine", "reason": "rubric_proposal"})


async def _apply_pending_rubric_decision(
    *, conn, loop_id: str, cfg: LoopConfig, state: LoopState,
    lineage: LineageTree, current_best: AgentVersion, emit: EventEmitter,
) -> None:
    """Pop pending_directive of kind=rubric_decision; apply approve/reject.

    Approve: swap cfg.rubric, persist new rubric_version, reset plateau counter,
             emit rubric_evolved with trigger=radical.
    Reject: emit rubric_evolution_rejected — counter unchanged so budget halts
            as plateau on the next iteration.
    Other directive kinds are ignored (stay popped — tracking system left to
    callers that own those kinds).
    """
    from .storage import pop_pending_directive
    from ..api.models import Rubric, RubricCriterion

    row = conn.execute(
        "SELECT kind FROM pending_directives WHERE loop_id=?", (loop_id,)
    ).fetchone()
    if row is None:
        return
    kind = row[0] if not hasattr(row, "keys") else row["kind"]
    if kind != "rubric_decision":
        return  # leave it for whoever owns that kind

    directive = pop_pending_directive(conn, loop_id=loop_id)
    if directive is None:
        return
    payload = _json.loads(directive["payload_json"])
    if not isinstance(payload, dict):
        return

    if not payload.get("approved"):
        emit.emit("rubric_evolution_rejected", {
            "reason": payload.get("reason") or "user_rejected",
        })
        return

    rubric_dict = payload.get("rubric")
    if not isinstance(rubric_dict, dict) or not rubric_dict.get("criteria"):
        emit.emit("rubric_evolution_failed", {"reason": "approve_missing_rubric"})
        return

    new_rubric = Rubric(criteria=[
        RubricCriterion(**c) for c in rubric_dict["criteria"]
    ])
    parent_layer = lineage.nodes[current_best.id].layer if current_best.id in lineage.nodes else 0
    try:
        version_id = _persist_rubric_evolution(
            conn, loop_id=loop_id, new_rubric=new_rubric,
            parent_version_id=state.current_rubric_version_id,
            layer_introduced=parent_layer, generated_from="radical_user_approved",
            council_drift_summary=None,
        )
        state.current_rubric_version_id = version_id
        cfg.rubric = {
            "criteria": [
                {"name": c.name, "description": c.description, "weight": c.weight}
                for c in new_rubric.criteria
            ],
        }
        # Plateau reset so engine continues
        state.plateau_counter = 0
        emit.emit("rubric_evolved", {
            "version_id": version_id,
            "trigger": "radical",
            "rationale": payload.get("rationale", ""),
        })
    except Exception as e:  # noqa: BLE001
        emit.emit("rubric_evolution_failed", {
            "reason": f"persist_failed: {type(e).__name__}: {e}",
        })


def _persist_proposals_and_emit(
    *, conn, loop_id: str, proposals: list, emit: EventEmitter, trigger: str,
) -> None:
    """Persist each proposal + emit a strategy_proposed event per row.

    Status policy:
    - nth_layer trigger marks atomic/composed as auto_injected (intent flag)
    - plateau trigger keeps everything pending
    - novel-code stays pending regardless
    """
    if conn is None or not proposals:
        return
    from .storage import insert_strategy_proposal
    for p in proposals:
        if trigger == "nth_layer" and p.estimated_effort in ("atomic", "composed"):
            status = "auto_injected"
        else:
            status = "pending"
        try:
            insert_strategy_proposal(
                conn,
                proposal_id=p.proposal_id, loop_id=loop_id,
                name=p.name, description=p.description,
                source_urls=list(p.source_urls),
                authority_score=p.authority_score,
                estimated_effort=p.estimated_effort,
                pseudocode=p.pseudocode, status=status,
            )
            emit.emit("strategy_proposed", {
                "proposal_id": p.proposal_id, "name": p.name,
                "description": p.description,
                "source_urls": list(p.source_urls),
                "authority_score": p.authority_score,
                "estimated_effort": p.estimated_effort,
                "pseudocode": p.pseudocode, "status": status,
                "trigger": trigger,
            })
        except Exception as e:  # noqa: BLE001
            emit.emit("discovery_completed", {
                "error": f"persist_failed: {type(e).__name__}: {e}",
            })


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
    # Refresh the pause event for THIS loop's event loop. asyncio.Event is
    # loop-bound — without this, a stale event from a prior pytest-asyncio loop
    # would cause wait() to block forever. Default state is set (= running).
    reset_for_loop(loop_id)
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
            from .metrics import aggregate_lineage_metrics
            from .storage import insert_lineage_node
            # Aggregate metric atoms from ephemeral per-node trace store.
            m = aggregate_lineage_metrics(node._traces, node._per_sample_scores)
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
                tokens_in_total=m.tokens_in_total,
                tokens_out_total=m.tokens_out_total,
                reasoning_tokens_total=m.reasoning_tokens_total,
                cost_usd=m.cost_usd,
                latency_ms_p50=m.latency_ms_p50,
                latency_ms_p95=m.latency_ms_p95,
                turns_avg=m.turns_avg,
                tool_turns_avg=m.tool_turns_avg,
                n_samples=m.n_samples,
                score_ci_low=m.score_ci_low,
                score_ci_high=m.score_ci_high,
                score_std=m.score_std,
            )

    def _finalize(reason: str) -> LoopResult:
        if conn is not None:
            from .storage import set_loop_halted
            set_loop_halted(conn, loop_id=loop_id, halt_reason=reason)
        from .pause_registry import clear as _clear_pause
        _clear_pause(loop_id)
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

    # Noise floor: re-eval baseline 3× (Spec §6.1); capture traces for metric atoms.
    _baseline_traces: list[Trace] = []
    _baseline_scores: list[float] = []

    async def eval_baseline_once() -> float:
        t_list, s = await eval_fn(cfg.agent.spec, cfg.eval_batch)
        _baseline_traces.extend(t_list)
        _baseline_scores.append(s)
        return s

    baseline_mean, baseline_sigma = await measure_noise_floor(eval_baseline_once, runs=3)
    state.baseline_sigma = baseline_sigma
    cfg.agent.score = baseline_mean
    lineage = LineageTree.from_root(cfg.agent, loop_id=loop_id)
    # Attach baseline traces to root node for metric aggregation in _persist_node.
    root_node = lineage.nodes[cfg.agent.id]
    root_node._traces = list(_baseline_traces)
    root_node._per_sample_scores = list(_baseline_scores)
    _persist_node(root_node)
    emit.emit("baseline_scored", {
        "score": baseline_mean, "noise_sigma": baseline_sigma, "per_criterion": {},
    })

    current_best = cfg.agent

    while not state.halt_requested:
        # Phase 7: pause-await at iteration boundary. Default event is set so
        # this is a no-op fast path. POST /pause clears the event → blocks here
        # until POST /resume sets it again. Cancellable via task.cancel().
        await get_pause_event(loop_id).wait()

        # Phase 8: drain any pending rubric_decision the user wrote while paused.
        if conn is not None:
            await _apply_pending_rubric_decision(
                conn=conn, loop_id=loop_id, cfg=cfg, state=state,
                lineage=lineage, current_best=current_best, emit=emit,
            )

        # Phase 9 / D2 — plateau discovery trigger. Fires alongside radical
        # rubric evolution on plateau hit. Opt-in via ESCALON_DISCOVERY_ENABLED=1.
        import os as _os
        _discovery_enabled = _os.environ.get("ESCALON_DISCOVERY_ENABLED") == "1"
        if (
            _discovery_enabled
            and conn is not None
            and cfg.budget.plateau_patience is not None
            and state.plateau_counter >= cfg.budget.plateau_patience
            and not getattr(state, "plateau_discovery_attempted", False)
        ):
            try:
                from .discover import discover as _discover
                from ..api.models import Diagnosis as _Diag
                last_diag = getattr(state, "last_diagnosis", None) or _Diag(
                    failure_modes=[], block_blame=[],
                    root_cause="plateau — no prior diagnosis available",
                )
                proposals = await _discover(
                    diagnosis=last_diag,
                    archetype=getattr(cfg, "archetype", "unknown"),
                    task_description=getattr(cfg, "task_description", "") or "",
                    prior_proposals=list(getattr(state, "discovered_proposals", [])),
                    emit=emit.emit,
                    trigger="plateau",
                )
                _persist_proposals_and_emit(
                    conn=conn, loop_id=loop_id, proposals=proposals,
                    emit=emit, trigger="plateau",
                )
                if not hasattr(state, "discovered_proposals"):
                    state.discovered_proposals = []
                state.discovered_proposals.extend(proposals)
            except Exception as e:  # noqa: BLE001
                emit.emit("discovery_completed", {
                    "error": f"{type(e).__name__}: {e}", "trigger": "plateau",
                })
            state.plateau_discovery_attempted = True

        # Phase 8: plateau-with-radical-proposal gate. Fires once per loop, before
        # budget halts as plateau. Opt-in via ESCALON_RADICAL_RUBRIC_EVOLUTION=1 —
        # the proposer makes a live LLM call (no httpx timeout), so default-off
        # keeps unit tests and offline runs from hanging. Production wires it on.
        _radical_enabled = (
            _os.environ.get("ESCALON_RADICAL_RUBRIC_EVOLUTION") == "1"
        )
        if (
            _radical_enabled
            and conn is not None
            and cfg.budget.plateau_patience is not None
            and state.plateau_counter >= cfg.budget.plateau_patience
            and not state.plateau_proposal_attempted
        ):
            await _propose_radical_rubric_evolution(
                conn=conn, loop_id=loop_id, cfg=cfg, state=state,
                lineage=lineage, current_best=current_best, emit=emit,
            )
            state.plateau_proposal_attempted = True
            continue  # back to wait() — blocks until user decides + resumes

        exhausted, reason = cfg.budget.exhausted(state)
        if exhausted:
            return _finalize(reason)

        state.iter_n += 1
        parent = current_best
        emit.emit("iteration_start", {"iter": state.iter_n, "parent_version_id": parent.id})

        diagnosis = await diagnose_fn(parent, lineage.traces_of(parent))
        state.last_diagnosis = diagnosis  # P9: enables plateau-trigger discovery
        emit.emit("diagnosis_done", diagnosis.model_dump())

        parent_node = lineage.nodes[parent.id]
        result = await meta_select_fn(
            arch=parent.arch_profile,
            diagnosis=diagnosis,
            rubric=cfg.rubric,
            library=cfg.strategy_library,
            local_history=lineage.failures_for(parent_node),
            loop_id=loop_id,
            iter_n=state.iter_n,
            conn=conn,
            emit=emit.emit,
        )
        if result is None:
            state.plateau_counter += 1
            continue

        # Normalize to list[StrategyPick] — back-compat: single pick wraps as length-1 list
        picks: list[StrategyPick] = (
            list(result) if isinstance(result, list) else [result]
        )
        if not picks:
            state.plateau_counter += 1
            continue

        for _p in picks:
            from ..api.models import ComposedPick as _CP
            if isinstance(_p, _CP):
                emit.emit("strategy_picked", {
                    "strategy": f"composed:{'+'.join(m.strategy for m in _p.plan)}",
                    "target": "+".join(m.target for m in _p.plan),
                    "rationale": _p.composition_rationale,
                    "expected_gain": _p.expected_gain,
                    "source": "auto",
                    "plan": [
                        {"strategy": m.strategy, "target": m.target,
                         "hyperparams": m.hyperparams or {}}
                        for m in _p.plan
                    ],
                })
            else:
                emit.emit("strategy_picked", {
                    "strategy": _p.strategy, "target": _p.target,
                    "rationale": _p.rationale, "expected_gain": _p.expected_gain,
                    "source": "auto",
                })

        # Build + score K variants in parallel
        async def _build_and_score(p: StrategyPick):
            from .cost_meter import cost_delta as _cost_delta
            _cost_before = cost_meter.snapshot() if cost_meter is not None else None
            try:
                v = await apply_strategy_fn(
                    parent, p,
                    lineage.worst_traces_of(parent, k=5),
                    cfg.rubric,
                )
            except BuildError as e:
                from ..api.models import ComposedPick as _CP2
                strat_name = (
                    f"composed:{'+'.join(m.strategy for m in p.plan)}"
                    if isinstance(p, _CP2)
                    else p.strategy
                )
                emit.emit("variant_build_failed", {"strategy": strat_name, "error": str(e)})
                return None
            if lineage.has_canonical(v):
                emit.emit("variant_rejected", {
                    "version_id": v.id, "reason": "duplicate", "failing_examples": [],
                })
                return None
            emit.emit("variant_built", {"version_id": v.id, "diff": {}})
            traces_local, score_local = await eval_fn(v.spec, cfg.eval_batch)
            v.score = score_local
            delta_local = score_local - current_best.score
            pc_local, em_local = await _collect_eval_metadata(v.spec, traces_local)
            _cost_after = cost_meter.snapshot() if cost_meter is not None else None
            _cost_telemetry = (
                _cost_delta(_cost_before, _cost_after)
                if (_cost_before is not None and _cost_after is not None)
                else {}
            )
            emit.emit("variant_scored", {
                "version_id": v.id, "score": score_local, "delta": delta_local,
                "per_criterion": pc_local,
            })
            return (p, v, traces_local, score_local, delta_local, pc_local, em_local, _cost_telemetry)

        # Sequential for K-picks — asyncio.gather over child coroutines triggers
        # CancelledError under TestClient's portal lifecycle when the portal closes
        # mid-iteration. Sequential is slower for true parallelism but correct under
        # all caller harnesses. True parallel batching lives in real_eval_fn (Phase 5b).
        candidates = []
        for _p in picks:
            _result = await _build_and_score(_p)
            if _result is not None:
                candidates.append(_result)
        if not candidates:
            state.plateau_counter += 1
            continue

        # Persist all candidates to lineage (in-memory; accepted=False until advance_spine)
        for (_p, _v, _tv, _sv, _dv, _pc, _em, _ct) in candidates:
            from ..api.models import ComposedPick as _CP3
            if isinstance(_p, _CP3):
                _pick_strategy = f"composed:{'+'.join(m.strategy for m in _p.plan)}"
                _pick_target = "+".join(m.target for m in _p.plan)
                _pick_rationale = _p.composition_rationale
            else:
                _pick_strategy = _p.strategy
                _pick_target = _p.target
                _pick_rationale = _p.rationale
            _node = lineage.add(
                variant=_v, parent=parent_node, score=_sv, traces=_tv,
                pick_strategy=_pick_strategy, pick_target=_pick_target,
                rationale=_pick_rationale, source="auto", delta=_dv,
                per_criterion=_pc, eval_metadata=_em,
                tokens_in_total=_ct.get("tokens_in"),
                tokens_out_total=_ct.get("tokens_out"),
                cost_usd=_ct.get("cost_usd"),
            )
            # Attach traces/scores to node for metric aggregation in _persist_node.
            _node._traces = list(_tv)
            _node._per_sample_scores = [_sv]

        # Pick winner by highest score; unpack into legacy variable names so the
        # downstream accept/reject + drift hook code keeps working unchanged.
        candidates.sort(key=lambda c: c[3], reverse=True)
        (pick, variant, traces_v, score_v, delta, per_criterion_v, eval_metadata_v, _winner_ct) = candidates[0]

        # Persist losers (non-winner candidates) with accepted=0 to DB
        for (_p_l, _v_l, *_rest) in candidates[1:]:
            _persist_node(lineage.nodes[_v_l.id])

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

            # Phase 9 / D2 — Nth-layer discovery trigger.
            # Fires after a successful layer advance when new_layer is a
            # multiple of cfg.budget.discovery_interval_layers. Opt-in via
            # ESCALON_DISCOVERY_ENABLED=1.
            _discovery_enabled_nth = _os.environ.get("ESCALON_DISCOVERY_ENABLED") == "1"
            try:
                interval = getattr(cfg.budget, "discovery_interval_layers", None)
                new_layer = lineage.nodes[variant.id].layer
                if (
                    _discovery_enabled_nth
                    and interval and interval > 0
                    and new_layer > 0
                    and new_layer % interval == 0
                ):
                    from .discover import discover as _discover
                    proposals = await _discover(
                        diagnosis=diagnosis,
                        archetype=getattr(cfg, "archetype", "unknown"),
                        task_description=getattr(cfg, "task_description", "") or "",
                        prior_proposals=list(getattr(state, "discovered_proposals", [])),
                        emit=emit.emit,
                        trigger="nth_layer",
                    )
                    _persist_proposals_and_emit(
                        conn=conn, loop_id=loop_id, proposals=proposals,
                        emit=emit, trigger="nth_layer",
                    )
                    if not hasattr(state, "discovered_proposals"):
                        state.discovered_proposals = []
                    state.discovered_proposals.extend(proposals)
            except Exception as e:  # noqa: BLE001
                emit.emit("discovery_completed", {
                    "error": f"{type(e).__name__}: {e}", "trigger": "nth_layer",
                })

            # === Phase 4b: rubric evolution gentle at layer-boundary ===
            try:
                layer_drifts = _compute_layer_drift_signal(traces_v)
                if layer_drifts:
                    from ..eval.drift import has_persistent_drift
                    drifted = has_persistent_drift(layer_drifts)
                    if drifted:
                        # Aggregate council rationales for the drifted criteria
                        rationales: dict[str, list[str]] = {name: [] for name in drifted}
                        for t in traces_v:
                            meta = getattr(t, "eval_metadata", None) or (t.get("eval_metadata") if isinstance(t, dict) else None)
                            if not isinstance(meta, dict):
                                continue
                            council = meta.get("council") or {}
                            for outlier in council.get("outliers", []):
                                for crit in drifted:
                                    rationales[crit].append(outlier.get("justification", ""))

                        from ..eval.rubric_evolution import evolve_rubric_gentle
                        from ..api.models import Rubric, RubricCriterion
                        prior = cfg.rubric
                        if isinstance(prior, dict) and prior.get("criteria"):
                            prev_r = Rubric(criteria=[
                                RubricCriterion(**c) if isinstance(c, dict) else c
                                for c in prior["criteria"]
                            ])
                        elif isinstance(prior, Rubric):
                            prev_r = prior
                        else:
                            prev_r = None

                        if prev_r is not None:
                            new_rubric = await evolve_rubric_gentle(
                                prev_rubric=prev_r,
                                drifted=drifted,
                                rationales=rationales,
                            )
                            drift_summary = {
                                name: sum(d.get(name, 0.0) for d in layer_drifts) / len(layer_drifts)
                                for name in drifted
                            }
                            try:
                                version_id = _persist_rubric_evolution(
                                    conn,
                                    loop_id=loop_id,
                                    new_rubric=new_rubric,
                                    parent_version_id=state.current_rubric_version_id,
                                    layer_introduced=lineage.nodes[variant.id].layer,
                                    generated_from="gentle_drift",
                                    council_drift_summary=drift_summary,
                                )
                                state.current_rubric_version_id = version_id
                                # Update cfg.rubric so subsequent layers see the new criteria
                                cfg.rubric = {
                                    "criteria": [
                                        {"name": c.name, "description": c.description, "weight": c.weight}
                                        for c in new_rubric.criteria
                                    ]
                                }
                                emit.emit("rubric_evolved", {
                                    "version_id": version_id,
                                    "drifted_criteria": drifted,
                                    "drift_summary": drift_summary,
                                    "trigger": "gentle_drift",
                                })
                                # TODO Phase 4b.2: re-score the spine under new rubric for
                                # honest forward comparisons. For now, only forward layers
                                # use the new rubric; off-spine variants are frozen at
                                # their original rubric_version (which we don't yet stamp).
                            except Exception as e:  # noqa: BLE001
                                # Persistence failure is non-fatal — log and continue
                                emit.emit("rubric_evolution_failed", {
                                    "reason": f"{type(e).__name__}: {e}",
                                })
            except Exception as e:  # noqa: BLE001
                # Drift detection itself shouldn't break the loop
                emit.emit("rubric_evolution_failed", {
                    "reason": f"{type(e).__name__}: {e}",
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

        # Phase 6 / D1: reflection between iterations
        try:
            from .reflect import synthesize_reflection
            _accepted = (current_best.id == variant.id)
            _recent = [
                n.strategy for n in list(lineage.nodes.values())[-5:]
                if getattr(n, "strategy", None)
            ]
            from ..api.models import ComposedPick as _CP4
            if isinstance(pick, _CP4):
                _last_pick_strat = f"composed:{'+'.join(m.strategy for m in pick.plan)}"
                _last_pick_target = "+".join(m.target for m in pick.plan)
                _last_pick_rationale = pick.composition_rationale
            else:
                _last_pick_strat = pick.strategy
                _last_pick_target = pick.target
                _last_pick_rationale = pick.rationale
            _note = synthesize_reflection(
                iter_n=state.iter_n,
                diagnosis_root_cause=diagnosis.root_cause,
                last_pick={"strategy": _last_pick_strat, "target": _last_pick_target,
                           "rationale": _last_pick_rationale},
                last_delta=float(delta),
                accepted=_accepted,
                plateau_counter=state.plateau_counter,
                recent_strategies=_recent,
            )
            emit.emit("reflection_emitted", _note.to_dict())
        except Exception:  # noqa: BLE001
            # Reflection is purely narrative — never break the loop
            pass

    return _finalize("user")
