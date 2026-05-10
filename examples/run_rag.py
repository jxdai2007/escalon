"""Run the ReAct + RAG agent (HotpotQA) through optimize.

Usage:
    python examples/run_rag.py [--n 5]

Equivalent CLI:
    escalon run rag hotpotqa --n 5
"""

from __future__ import annotations

import argparse
import sys

from escalon.cli import main


def run(n: int) -> int:
    return main(["run", "rag", "hotpotqa", "--n", str(n)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run RAG agent through optimize loop.")
    parser.add_argument("--n", type=int, default=5)
    args = parser.parse_args()
    sys.exit(run(args.n))
