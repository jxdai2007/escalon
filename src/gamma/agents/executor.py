"""Block executor — interprets Block.meta flags at runtime.

Strategies mutate specs (DESIGN §5.7); runners interpret those mutations here.
Supported meta flags:
  - self_consistency_n: int — run N samples + aggregate (DESIGN App C)
  - self_refine_max_iters: int + reflection_prompt: str — reflect-revise loop
  - temperature_override: float — used under self_consistency
  - aggregator: "exact_match" | "llm_vote" — self_consistency aggregation mode

Blocks flagged with `is_critic` or `is_summarizer` are handled by the pipeline
runners (per-agent), not here. This function executes one logical block's LLM
work and returns its aggregated output.
"""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..eval.client import LLMClient
from .base import Block


@dataclass
class ExecSample:
    idx: int
    text: str
    error: str | None = None


@dataclass
class BlockExecResult:
    output: str
    samples: list[ExecSample] = field(default_factory=list)
    iterations: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


async def execute_block(
    block: Block,
    user_content: str,
    *,
    client: LLMClient | None = None,
    system_override: str | None = None,
    task_description: str = "",
) -> BlockExecResult:
    client = client or LLMClient()
    system = system_override if system_override is not None else block.prompt
    max_tokens = block.max_tokens
    temperature = block.temperature

    n = int(block.meta.get("self_consistency_n", 1) or 1)
    refine_iters = int(block.meta.get("self_refine_max_iters", 0) or 0)

    if n <= 1 and refine_iters <= 0:
        text = await client.complete(
            block.model,
            [{"role": "user", "content": user_content}],
            max_tokens=max_tokens, temperature=temperature, system=system,
        )
        return BlockExecResult(output=text.strip(), meta={"path": "base"})

    if n > 1:
        return await _run_self_consistency(
            block, user_content, system, max_tokens, client, task_description, n,
        )

    return await _run_self_refine(
        block, user_content, system, max_tokens, temperature, client, refine_iters,
    )


async def _run_self_consistency(
    block: Block,
    user_content: str,
    system: str,
    max_tokens: int,
    client: LLMClient,
    task_description: str,
    n: int,
) -> BlockExecResult:
    temp = float(block.meta.get("temperature_override", max(0.7, block.temperature)))
    tasks = [
        client.complete(
            block.model,
            [{"role": "user", "content": user_content}],
            max_tokens=max_tokens, temperature=temp, system=system,
        )
        for _ in range(n)
    ]
    raws = await asyncio.gather(*tasks, return_exceptions=True)
    samples: list[ExecSample] = []
    valid: list[str] = []
    for i, r in enumerate(raws):
        if isinstance(r, Exception):
            samples.append(ExecSample(idx=i, text="", error=type(r).__name__))
        else:
            t = r.strip()
            samples.append(ExecSample(idx=i, text=t))
            if t:
                valid.append(t)
    if not valid:
        return BlockExecResult(output="", samples=samples, meta={"path": "self_consistency", "n": n})
    agg = str(block.meta.get("aggregator", "llm_vote"))
    winner = await _aggregate(valid, agg, task_description, block.model, client)
    return BlockExecResult(
        output=winner,
        samples=samples,
        meta={"path": "self_consistency", "n": n, "aggregator": agg},
    )


async def _run_self_refine(
    block: Block,
    user_content: str,
    system: str,
    max_tokens: int,
    temperature: float,
    client: LLMClient,
    refine_iters: int,
) -> BlockExecResult:
    reflection_prompt = str(block.meta.get(
        "reflection_prompt",
        "Review the output for errors or unclear parts. If issues, list 1-2. If none, say OK.",
    ))
    iters: list[str] = []
    current = await client.complete(
        block.model,
        [{"role": "user", "content": user_content}],
        max_tokens=max_tokens, temperature=temperature, system=system,
    )
    current = current.strip()
    iters.append(current)

    for _ in range(refine_iters):
        reflect_msg = f"OUTPUT:\n{current}\n\n{reflection_prompt}"
        reflect_raw = await client.complete(
            block.model,
            [{"role": "user", "content": reflect_msg}],
            max_tokens=300, temperature=0.0, system=system,
        )
        if _is_no_issue(reflect_raw):
            break
        revise_msg = (
            f"ORIGINAL TASK:\n{user_content}\n\nPREVIOUS OUTPUT:\n{current}\n\n"
            f"REFLECTION:\n{reflect_raw.strip()}\n\nProduce the revised output."
        )
        current = await client.complete(
            block.model,
            [{"role": "user", "content": revise_msg}],
            max_tokens=max_tokens, temperature=temperature, system=system,
        )
        current = current.strip()
        iters.append(current)

    return BlockExecResult(
        output=current,
        iterations=iters,
        meta={"path": "self_refine", "ran_iters": len(iters) - 1},
    )


async def _aggregate(
    samples: list[str],
    mode: str,
    task_description: str,
    model: str,
    client: LLMClient,
) -> str:
    if not samples:
        return ""
    if mode in ("exact_match", "majority"):
        counts = Counter(s.strip() for s in samples)
        return counts.most_common(1)[0][0]
    # llm_vote: ask LLM to pick best index.
    listing = "\n".join(f"[{i}] {s[:500]}" for i, s in enumerate(samples))
    msg = (
        f"TASK:\n{task_description}\n\nCandidates:\n{listing}\n\n"
        "Return ONLY the 0-based index of the best candidate. No prose."
    )
    try:
        raw = await client.complete(
            model,
            [{"role": "user", "content": msg}],
            max_tokens=10, temperature=0.0,
        )
        m = re.search(r"\d+", raw)
        if m:
            idx = int(m.group(0))
            if 0 <= idx < len(samples):
                return samples[idx]
    except Exception:
        pass
    return samples[0]


_OK_RE = re.compile(r"^\s*(ok|no issues?|looks? good|everything.{0,15}(ok|good))\b", re.IGNORECASE)


def _is_no_issue(reflection: str) -> bool:
    s = reflection.strip()
    if not s:
        return True
    return bool(_OK_RE.match(s))
