"""Escalon agent — self-contained runtime.

Embedded verbatim into generated `agent.py` exports. MUST NOT import from
`escalon.*` — only stdlib, anthropic, openai, httpx.

Block executor + strategy wrappers (self-consistency, self-refine, critic-insert,
context-compress) ported from src/escalon/agents/executor.py and
src/escalon/strategies/.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any


# === Strategy wrappers ========================================================

async def _self_consistency(
    block: dict, ctx: str, n: int, aggregator: str,
) -> tuple[str, list[dict]]:
    """Run block N times in parallel, aggregate.

    Aggregators:
      - "majority": text-equality majority vote
      - "exact_match": same as majority but strips whitespace
      - "llm_vote": delegates to a separate llm-pick block (NOT supported in v1 export;
                    falls back to majority)
    """
    coros = [_call_llm(block["model"], _build_prompt(block["prompt"], ctx),
                       max_tokens=block.get("max_tokens", 1024),
                       temperature=block.get("temperature", 0.7)) for _ in range(n)]
    results = await asyncio.gather(*coros)
    samples = [r[0] for r in results]
    metas = [r[1] for r in results]
    if aggregator in ("exact_match", "majority"):
        if aggregator == "exact_match":
            samples = [s.strip() for s in samples]
        counts: dict[str, int] = {}
        for s in samples:
            counts[s] = counts.get(s, 0) + 1
        winner = max(counts.items(), key=lambda x: x[1])[0]
    else:
        # llm_vote not supported in v1; fall back to majority
        counts = {}
        for s in samples:
            counts[s] = counts.get(s, 0) + 1
        winner = max(counts.items(), key=lambda x: x[1])[0]
    return winner, [{"strategy": "self_consistency", "n": n, "aggregator": aggregator, **metas[i]} for i in range(n)]


async def _self_refine(
    block: dict, ctx: str, max_iters: int,
) -> tuple[str, list[dict]]:
    """Reflect-revise loop, capped at max_iters."""
    judge_model = block.get("meta", {}).get("judge_model", block["model"])
    out, m0 = await _call_llm(block["model"], _build_prompt(block["prompt"], ctx),
                              max_tokens=block.get("max_tokens", 1024),
                              temperature=block.get("temperature", 0.0))
    metas = [{"strategy": "self_refine", "iter": 0, **m0}]
    last = out
    for i in range(max_iters):
        reflect_prompt = (
            f"Task: {block['prompt']}\nContext: {ctx}\nCurrent output:\n{last}\n\n"
            "Critique the output. If it satisfies the task, reply exactly: ACCEPT. "
            "Otherwise list specific issues."
        )
        verdict, m_v = await _call_llm(judge_model, [{"role": "user", "content": reflect_prompt}],
                                       max_tokens=512, temperature=0.0)
        metas.append({"strategy": "self_refine", "iter": i, "verdict": verdict[:200], **m_v})
        if verdict.strip().startswith("ACCEPT"):
            break
        revise_prompt = (
            f"Task: {block['prompt']}\nContext: {ctx}\nPrevious output:\n{last}\n"
            f"Critic feedback: {verdict}\nProduce an improved output."
        )
        last, m_r = await _call_llm(block["model"], [{"role": "user", "content": revise_prompt}],
                                    max_tokens=block.get("max_tokens", 1024),
                                    temperature=block.get("temperature", 0.0))
        metas.append({"strategy": "self_refine", "iter": i, "revise": True, **m_r})
    return last, metas


# === Block dispatch ===========================================================

async def _run_block(block: dict, ctx: str) -> tuple[str, list[dict]]:
    meta = block.get("meta", {}) or {}
    if meta.get("self_consistency_n", 0) > 1:
        return await _self_consistency(block, ctx, int(meta["self_consistency_n"]),
                                       meta.get("aggregator", "majority"))
    if meta.get("self_refine_max_iters", 0) > 0:
        return await _self_refine(block, ctx, int(meta["self_refine_max_iters"]))
    out, m = await _call_llm(block["model"], _build_prompt(block["prompt"], ctx),
                             max_tokens=block.get("max_tokens", 1024),
                             temperature=block.get("temperature", 0.0))
    return out, [{"strategy": None, **m}]


# === LLM client ===============================================================

async def _call_llm(
    model: str, messages: list[dict], *,
    max_tokens: int = 1024, temperature: float = 0.0,
) -> tuple[str, dict[str, Any]]:
    """Provider dispatch by `model` prefix.

    Recognized prefixes:
      anthropic/      -> Anthropic SDK
      openai/         -> OpenAI SDK
      openrouter/     -> OpenRouter HTTP
    """
    t0 = time.perf_counter()
    if model.startswith("anthropic/"):
        from anthropic import AsyncAnthropic
        client = AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        bare = model.removeprefix("anthropic/")
        resp = await client.messages.create(
            model=bare, max_tokens=max_tokens, temperature=temperature,
            messages=[{"role": m["role"], "content": m["content"]} for m in messages],
        )
        text = resp.content[0].text if resp.content else ""
        usage = resp.usage
        tokens_in = getattr(usage, "input_tokens", 0)
        tokens_out = getattr(usage, "output_tokens", 0)
    elif model.startswith("openai/"):
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        bare = model.removeprefix("openai/")
        resp = await client.chat.completions.create(
            model=bare, max_tokens=max_tokens, temperature=temperature, messages=messages,
        )
        text = resp.choices[0].message.content or ""
        u = resp.usage
        tokens_in = getattr(u, "prompt_tokens", 0)
        tokens_out = getattr(u, "completion_tokens", 0)
    else:
        # OpenRouter (also handles "openrouter/anthropic/...")
        import httpx
        api_key = os.environ.get("OPENROUTER_API_KEY")
        bare = model.removeprefix("openrouter/")
        async with httpx.AsyncClient(timeout=120) as http:
            resp = await http.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": bare, "max_tokens": max_tokens, "temperature": temperature, "messages": messages},
            )
            resp.raise_for_status()
            body = resp.json()
            text = body["choices"][0]["message"]["content"]
            u = body.get("usage", {})
            tokens_in = u.get("prompt_tokens", 0)
            tokens_out = u.get("completion_tokens", 0)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return text, {"tokens_in": tokens_in, "tokens_out": tokens_out, "latency_ms": latency_ms}


# === Helpers ==================================================================

def _build_prompt(template: str, ctx: str) -> list[dict]:
    """Render `template` with `{input}` substitution; return chat messages list."""
    rendered = template.replace("{input}", ctx)
    return [{"role": "user", "content": rendered}]


# === Entry point ==============================================================

async def run(spec: dict, input_text: str) -> tuple[str, dict]:
    """Execute the agent spec on input_text. Returns (output, trace_summary)."""
    ctx = input_text
    all_metas: list[dict] = []
    for block in spec["blocks"]:
        out, metas = await _run_block(block, ctx)
        all_metas.extend(metas)
        ctx = out
    trace = {
        "agent_id": spec.get("agent_id"),
        "turns": len(all_metas),
        "tokens_in": sum(m.get("tokens_in", 0) for m in all_metas),
        "tokens_out": sum(m.get("tokens_out", 0) for m in all_metas),
        "latency_ms": sum(m.get("latency_ms", 0) for m in all_metas),
        "steps": all_metas,
    }
    return ctx, trace
