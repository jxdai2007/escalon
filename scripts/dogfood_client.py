"""Smoke-test LLMClient with a real OpenRouter call.

Usage: uv run python scripts/dogfood_client.py
Requires: OPENROUTER_API_KEY in env (read from .env via python-dotenv).
Cost: ~$0.0001 per run.
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv

from escalon.eval.client import LLMClient
from escalon.loop.cost_meter import CostMeter


async def main() -> int:
    load_dotenv()  # loads .env into environ

    if not os.environ.get("OPENROUTER_API_KEY"):
        print("ERROR: OPENROUTER_API_KEY not set in .env")
        return 1

    cm = CostMeter()
    client = LLMClient(cost_meter=cm)

    model_spec = "openrouter/anthropic/claude-haiku-4-5"
    content = await client.complete(
        model=model_spec,
        messages=[
            {
                "role": "user",
                "content": "Respond with exactly these four words: 'hello from escalon dogfood'.",
            },
        ],
        max_tokens=50,
        temperature=0.0,
        system="",
    )
    print(f"Model response: {content!r}")

    bucket = cm.by_provider.get(model_spec, {})
    print(f"Tokens: in={bucket.get('tokens_in', 0)}, out={bucket.get('tokens_out', 0)}")
    print(f"Cost: ${cm.total_usd:.6f}")

    if not content or not content.strip():
        print("FAIL: empty content")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
