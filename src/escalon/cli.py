"""escalon CLI entry point.

Dispatch table for `escalon <subcommand>`. Each subcommand wraps an existing
pipeline module (loop engine, orchestrator runner, bakeoff runner, export,
or uvicorn). Output is plain stdout, one event per line, ANSI color when TTY.
"""

from __future__ import annotations

import argparse
import sys

__version__ = "0.2.0"


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    return args.func(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="escalon",
        description="Architecture-aware meta-optimizer for LLM agents.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"escalon {__version__}",
    )
    sub = parser.add_subparsers(dest="cmd", metavar="<subcommand>")

    # run
    p_run = sub.add_parser("run", help="Full optimize loop on (agent, task).")
    p_run.add_argument("agent", help="Agent name (e.g. humor, coder, rag).")
    p_run.add_argument("task", help="Task / dataset name (e.g. humor_nyer, humaneval).")
    p_run.add_argument("--n", type=int, default=5, help="Eval batch size (default 5).")
    p_run.add_argument("--out", default="runs/", help="Output directory for run artifacts.")
    p_run.set_defaults(func=_cmd_run)

    # bench
    p_bench = sub.add_parser("bench", help="Baseline-only run (no optimize).")
    p_bench.add_argument("agent")
    p_bench.add_argument("task")
    p_bench.add_argument("--n", type=int, default=5)
    p_bench.set_defaults(func=_cmd_bench)

    # matrix
    p_matrix = sub.add_parser("matrix", help="Cross-model x cross-task matrix.")
    p_matrix.add_argument("agents", help="Comma-separated agent list.")
    p_matrix.add_argument("tasks", help="Comma-separated task list.")
    p_matrix.set_defaults(func=_cmd_matrix)

    # export
    p_export = sub.add_parser("export", help="Bundle a completed run as a zip.")
    p_export.add_argument("run_id")
    p_export.add_argument("--out", default=".", help="Directory to write the zip.")
    p_export.set_defaults(func=_cmd_export)

    # serve
    p_serve = sub.add_parser("serve", help="Start FastAPI HTTP backend.")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.set_defaults(func=_cmd_serve)

    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    import asyncio

    from escalon.cli_format import emit

    try:
        return asyncio.run(_run_async(args))
    except KeyboardInterrupt:
        emit("ERROR", "interrupted")
        return 130


async def _run_async(args: argparse.Namespace) -> int:
    import os

    # 1. Resolve agent
    from escalon.api.reference_agents import REFERENCE_AGENTS, _load_batch
    from escalon.cli_format import emit

    ref = next((r for r in REFERENCE_AGENTS if r["agent_id"] == args.agent), None)
    if ref is None:
        emit("ERROR", f"unknown agent {args.agent!r}; known: humor, coder, rag")
        return 1
    task_description = ref.get("task_description", args.task)

    # 2. Build spec
    try:
        from escalon.loop.background import _build_default_spec_for
        spec = _build_default_spec_for(args.agent, task_description)
    except Exception as e:
        emit("ERROR", f"spec build failed: {e}")
        return 1

    # 3. Load eval batch
    try:
        rows = _load_batch(args.agent, args.n)
        if not rows:
            emit("ERROR", f"no eval rows for task {args.task!r}")
            return 1
    except Exception as e:
        emit("ERROR", f"dataset load failed: {e}")
        return 1

    # 4. Emit INTROSPECT (not an engine event — emit directly)
    archetype = spec.archetype
    emit("INTROSPECT", f"agent={args.agent} archetype={archetype} blocks={len(spec.blocks)}")

    # 5. Build LoopConfig
    from escalon.loop.config import AgentVersion, Budget, LoopConfig

    # Budget scales with n + mock vs real. Real path needs minutes per LLM call;
    # mock is instant. Strategy library uses all 5 v0 strategies so the
    # selector has real choices to make.
    use_mock_for_budget = os.environ.get("ESCALON_USE_MOCK_PIPELINE", "1") == "1"
    if use_mock_for_budget:
        budget = Budget(max_iterations=2, max_wall_seconds=60, plateau_patience=None)
    else:
        # Real-LLM: allow ~5 min per sample for n iterations of variant testing.
        budget = Budget(
            max_iterations=4,
            max_wall_seconds=max(600, args.n * 60),
            plateau_patience=None,
        )

    cfg = LoopConfig(
        agent=AgentVersion(id=f"cli-{args.agent}-root", spec=spec, score=0.0, layer=0),
        eval_batch=rows,
        rubric={"criteria": [{"name": "demo", "description": "d", "weight": 1.0}]},
        strategy_library=[
            "prompt-rewrite",
            "critic-insert",
            "self-consistency",
            "self-refine",
            "context-compress",
        ],
        mode="one_shot",
        budget=budget,
    )

    # 6. Build CLI emitter — maps engine event kinds to stage markers
    from escalon.loop.events import EventEmitter

    def _on_emit(event):
        kind = event.kind
        data = event.data
        if kind == "baseline_scored":
            score = data.get("score", 0.0)
            sigma = data.get("noise_sigma", 0.0)
            emit("BASELINE", f"n={len(rows)} mu={score:.3f} sigma={sigma:.3f}")
        elif kind == "diagnosis_done":
            root = data.get("root_cause", "?") if isinstance(data, dict) else "?"
            emit("DIAGNOSE", f"root_cause={root}")
        elif kind == "strategy_picked":
            strat = data.get("strategy", "?")
            target = data.get("target", "?")
            emit("SELECT", f"strategy={strat} target={target}")
        elif kind == "variant_scored":
            vid = data.get("version_id", data.get("strategy", "?"))
            mu = data.get("score", data.get("mean_score", 0.0))
            delta = data.get("delta", 0.0)
            emit("EXECUTE", f"variant={vid} mu={mu:.3f} delta={delta:+.3f}")

    cli_emitter = EventEmitter(loop_id=f"cli-{args.agent}", on_emit=_on_emit)

    # 7. Pick mock vs real plug-fns
    use_mock = os.environ.get("ESCALON_USE_MOCK_PIPELINE", "1") == "1"
    if not use_mock and not os.environ.get("OPENROUTER_API_KEY"):
        emit("ERROR", "real pipeline requires OPENROUTER_API_KEY; set ESCALON_USE_MOCK_PIPELINE=1 for mock")
        return 1

    if use_mock:
        from escalon.loop.mock_pipeline import make_mock_fns
        eval_fn, diagnose_fn, pick_fn, apply_fn = make_mock_fns(spec)
    else:
        from escalon.loop.real_pipeline import build_real_pipeline
        pipeline = build_real_pipeline(agent_id=args.agent, rubric_obj=None, cost_meter=None, custom_meta={})
        eval_fn = pipeline["eval_fn"]
        diagnose_fn = pipeline["diagnose_fn"]
        pick_fn = pipeline["meta_select_fn"]
        apply_fn = pipeline["apply_strategy_fn"]

    # 8. Run the loop
    from escalon.loop.engine import run_loop

    try:
        result = await run_loop(
            cfg,
            eval_fn=eval_fn,
            diagnose_fn=diagnose_fn,
            meta_select_fn=pick_fn,
            apply_strategy_fn=apply_fn,
            emitter=cli_emitter,
        )
    except Exception as e:
        emit("ERROR", f"loop crashed: {type(e).__name__}: {e}")
        return 1

    # 9. Emit WINNER from LoopResult — defensive against missing fields
    try:
        winner = getattr(result, "current_best", None) or getattr(result, "best_agent", None)
        if winner is not None:
            wid = getattr(winner, "id", "?")
            wscore = getattr(winner, "score", None)
            score_str = f"{wscore:.3f}" if isinstance(wscore, (int, float)) else "?"
            emit("WINNER", f"agent={wid} mu={score_str}")
        else:
            emit("WINNER", "no winner — loop completed but no improved variant kept")
    except Exception as e:
        emit("ERROR", f"winner emit failed: {type(e).__name__}: {e}")
        return 1
    return 0


def _cmd_bench(args: argparse.Namespace) -> int:
    import asyncio

    from escalon.cli_format import emit
    try:
        return asyncio.run(_bench_async(args))
    except KeyboardInterrupt:
        emit("ERROR", "interrupted")
        return 130


async def _bench_async(args: argparse.Namespace) -> int:
    from escalon.api.reference_agents import REFERENCE_AGENTS, _load_batch
    from escalon.cli_format import emit

    ref = next((r for r in REFERENCE_AGENTS if r["agent_id"] == args.agent), None)
    if ref is None:
        emit("ERROR", f"unknown agent {args.agent!r}; known: humor, coder, rag")
        return 1

    task_description = ref.get("task_description", args.task)

    try:
        from escalon.loop.background import _build_default_spec_for
        spec = _build_default_spec_for(args.agent, task_description)
    except Exception as e:
        emit("ERROR", f"spec build failed: {e}")
        return 1

    try:
        rows = _load_batch(args.agent, args.n)
    except Exception as e:
        emit("ERROR", f"dataset load failed: {e}")
        return 1
    if not rows:
        emit("ERROR", f"no eval rows for task {args.task!r}")
        return 1

    # Pick score_fn matching api/routes.py pattern.
    from escalon.eval.rubric import FALLBACK_RUBRICS
    from escalon.orchestrator.scores import score_ground_truth, score_via_rubric
    if args.agent == "humor":
        score_fn = score_via_rubric(FALLBACK_RUBRICS["humor"])
    else:
        score_fn = score_ground_truth

    from escalon.orchestrator.runner import run_baseline
    try:
        result = await run_baseline(spec, rows, score_fn=score_fn)
    except Exception as e:
        emit("ERROR", f"bench failed: {type(e).__name__}: {e}")
        return 1

    emit("BASELINE", f"agent={args.agent} task={args.task} n={len(rows)} mu={result.mean_score:.3f}")
    return 0


def _cmd_matrix(args: argparse.Namespace) -> int:
    from escalon.cli_format import emit
    emit(
        "ERROR",
        "matrix subcommand is v1.0 — needs BakeoffStorage + Executor wiring. "
        "For v0.2.0, use the FastAPI backend: `escalon serve` then "
        "POST to /api/bakeoffs. See ROADMAP.md.",
    )
    return 2


def _cmd_export(args: argparse.Namespace) -> int:
    from escalon.cli_format import emit
    emit(
        "ERROR",
        "export subcommand is v1.0 — needs persistent run DB. "
        "For v0.2.0, runs are in-memory only via `escalon run`. "
        "See ROADMAP.md.",
    )
    return 2


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from escalon.cli_format import emit

    emit("SERVE", f"http://{args.host}:{args.port}  app=escalon.api.main:app")
    uvicorn.run("escalon.api.main:app", host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
