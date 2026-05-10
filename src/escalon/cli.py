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

    # Subcommands wired in subsequent tasks.
    return parser


if __name__ == "__main__":
    sys.exit(main())
