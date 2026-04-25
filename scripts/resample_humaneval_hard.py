"""Re-sample HumanEval to the 20 hardest problems.

Heuristic: longer canonical_solution == more complex algorithm == higher fail rate.
Validated informally by eyeballing: short solutions are one-liners; long ones need
multi-step logic (loops, recursion, edge-case handling).

Overwrites data/humaneval.jsonl with the new 20-problem subset.

Run: `uv run python scripts/resample_humaneval_hard.py [--n 20]`
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from datasets import load_dataset  # type: ignore[import-not-found]

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "humaneval.jsonl"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=20)
    args = ap.parse_args()

    ds = load_dataset("openai_humaneval", split="test")
    rows = [dict(x) for x in ds]

    # Sort by canonical_solution length, descending. Break ties by test-suite length.
    rows.sort(
        key=lambda r: (len(r.get("canonical_solution", "")), len(r.get("test", ""))),
        reverse=True,
    )
    hardest = rows[: args.n]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as f:
        for r in hardest:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"wrote {len(hardest)} hardest problems to {OUT}")
    print("\nTask IDs + canonical-solution lengths:")
    for r in hardest:
        print(f"  {r['task_id']}  {len(r['canonical_solution']):>5} chars  "
              f"{r['entry_point']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
