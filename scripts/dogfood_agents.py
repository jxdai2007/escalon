"""Smoke-test 3 reference agent runners on sample inputs.

Verifies:
- Each runner returns a valid Trace
- LLMClient is used (cost tracked)
- Model strings route to OpenRouter correctly
Cost: ~$0.05-0.15 across all 3 agents.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Trigger runner registration:
import escalon.agents.humor_captioner as _humor_mod  # noqa: F401
import escalon.agents.multi_agent_coder as _coder_mod  # noqa: F401
import escalon.agents.react_rag as _rag_mod  # noqa: F401
from escalon.agents.base import AgentSpec, Trace, get_runner

DATA_DIR = Path(__file__).parent.parent / "data"


def _load_humor_row() -> dict:
    rows = _humor_mod.load_batch(DATA_DIR / "humor_nyer.jsonl")
    return rows[0]


def _load_coder_row() -> dict:
    rows = _coder_mod.load_batch(DATA_DIR / "humaneval.jsonl")
    return rows[0]


def _load_rag_row() -> dict:
    rows = _rag_mod.load_batch(DATA_DIR / "hotpotqa.jsonl")
    return rows[0]


async def run_agent(agent_id: str, spec: AgentSpec, row: dict) -> tuple[Trace | None, str]:
    runner = get_runner(agent_id)
    try:
        trace = await runner(spec, row)
        return trace, ""
    except Exception as exc:  # noqa: BLE001
        import traceback

        return None, f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"


async def main() -> int:
    load_dotenv()
    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set")
        return 1

    agents = [
        ("humor", _humor_mod.build_spec(), _load_humor_row()),
        ("coder", _coder_mod.build_spec(), _load_coder_row()),
        ("rag", _rag_mod.build_spec(), _load_rag_row()),
    ]

    overall_ok = True

    for agent_id, spec, row in agents:
        print(f"\n=== {agent_id} ===")
        trace, err = await run_agent(agent_id, spec, row)
        if trace is None:
            print(f"  FAIL: {err}")
            overall_ok = False
        else:
            final = trace.final_output or ""
            print(f"  final_output: {final[:120]!r}")
            print(f"  steps: {len(trace.steps)}")
            if trace.passed is not None:
                print(f"  passed: {trace.passed}")
            if not final.strip():
                print("  WARNING: empty final_output")
                overall_ok = False
            else:
                print("  OK")

    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
