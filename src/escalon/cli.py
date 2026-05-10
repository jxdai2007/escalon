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


def _cmd_run(args: argparse.Namespace) -> int:  # pragma: no cover - stub
    raise NotImplementedError("wired in Task 6")


def _cmd_bench(args: argparse.Namespace) -> int:  # pragma: no cover - stub
    raise NotImplementedError("wired in Task 7")


def _cmd_matrix(args: argparse.Namespace) -> int:  # pragma: no cover - stub
    raise NotImplementedError("wired in Task 8")


def _cmd_export(args: argparse.Namespace) -> int:  # pragma: no cover - stub
    raise NotImplementedError("wired in Task 9")


def _cmd_serve(args: argparse.Namespace) -> int:  # pragma: no cover - stub
    raise NotImplementedError("wired in Task 10")


if __name__ == "__main__":
    sys.exit(main())
