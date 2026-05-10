"""Run the humor agent (New Yorker captions) through the optimize loop.

Usage:
    python examples/run_humor.py [--n 5]

Equivalent CLI:
    escalon run humor humor_nyer --n 5
"""

from __future__ import annotations

import argparse
import sys

from escalon.cli import main


def run(n: int) -> int:
    return main(["run", "humor", "humor_nyer", "--n", str(n)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run humor agent through optimize loop.")
    parser.add_argument("--n", type=int, default=5)
    args = parser.parse_args()
    sys.exit(run(args.n))
