"""Run the multi-agent coder (planner -> coder -> tester) through optimize.

Usage:
    python examples/run_coder.py [--n 5]

Equivalent CLI:
    escalon run coder humaneval --n 5
"""

from __future__ import annotations

import argparse
import sys

from escalon.cli import main


def run(n: int) -> int:
    return main(["run", "coder", "humaneval", "--n", str(n)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run coder agent through optimize loop.")
    parser.add_argument("--n", type=int, default=5)
    args = parser.parse_args()
    sys.exit(run(args.n))
