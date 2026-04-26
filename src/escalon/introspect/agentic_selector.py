"""Agentic-selector loop driver.

Replaces the fixed `select_strategies` for the real_pipeline path. Runs an
OpenAI tool-calling loop with a step budget; GPT-5.5 chooses tools (search,
reflection, output) and terminates by calling `final_picks`.

Spec §Q1-Q9. Architecture: see docs/superpowers/specs/2026-04-26-agentic-research-selector-design.md
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Callable

from ..eval.client import LLMClient, ToolCall
from .agent_tools import (
    ToolRegistry,
    build_tool_registry,
    dispatch_tool,
)

log = logging.getLogger(__name__)

DEFAULT_STEP_BUDGET = int(os.environ.get("ESCALON_AGENTIC_STEP_BUDGET", "10"))
DEFAULT_MODEL = "openrouter/openai/gpt-5.5"

SYSTEM_PROMPT = """You are an autonomous research-driven optimizer for AI agents.
Each iteration, you have a budget of tool calls to:
  • search papers/web/code for techniques that mitigate the diagnosed failure mode
  • read prior variants' lineage and council disagreement
  • reuse compositions from the proposal library (built up across iters)
  • register NEW compositions (chains of atomic strategies) for future iters
  • emit final_picks(...) to terminate

Atomic strategies available: prompt-rewrite, critic-insert, self-consistency, self-refine, context-compress.
Compositions are chains of these atomics with allowed hyperparams. Validation is strict.

Be efficient with tool calls. Surface your reasoning between calls.
"""


@dataclass
class AgenticSelectorResult:
    """What the agentic selector returns to the engine."""
    picks: list[dict]                              # the final picks (atomic + composed mix)
    research_trace: dict                           # provenance from final_picks
    steps_used: int                                # tool calls consumed (excluding final_picks)
    tools_called: dict[str, int]                   # tool_name -> count
    picks_kind_breakdown: dict[str, int]           # {"atomic": N, "composed": M}
    coerced: bool = False                          # True if hit step budget and forced final_picks


async def agentic_select_strategies(
    *,
    loop_id: str,
    iter_n: int,
    conn: sqlite3.Connection,
    valid_block_ids: set[str],
    diagnosis_summary: str,
    emit: Callable[[str, dict], None],
    env: dict[str, str] | None = None,
    model: str = DEFAULT_MODEL,
    step_budget: int = DEFAULT_STEP_BUDGET,
    client: LLMClient | None = None,
) -> AgenticSelectorResult:
    """Drive the GPT-5.5 tool-calling loop for ONE iter. Returns picks + telemetry."""
    if client is None:
        client = LLMClient()
    registry = build_tool_registry(env=env or dict(os.environ))

    context = {
        "loop_id": loop_id, "iter_n": iter_n, "conn": conn,
        "valid_block_ids": list(valid_block_ids),
        "emit": emit,
        "step": 0,
    }
    tools_called: dict[str, int] = {}

    user_prompt = (
        f"Loop {loop_id}, iter {iter_n}.\n\n"
        f"Diagnosis summary:\n{diagnosis_summary}\n\n"
        f"Valid block ids you can target: {sorted(valid_block_ids)}\n\n"
        f"Available tools: {sorted(t.name for t in registry.tools)}\n"
        f"Step budget: {step_budget} tool calls. Emit final_picks(...) when ready."
    )
    messages: list[dict] = [{"role": "user", "content": user_prompt}]

    steps_used = 0
    final_args: dict | None = None
    coerced = False

    for step in range(1, step_budget + 1):
        context["step"] = step
        resp = await client.complete_with_tools(
            model,
            messages=messages,
            tools=registry.tool_definitions_list(),
            tool_choice="auto",
            system=SYSTEM_PROMPT,
            max_tokens=4000,
            temperature=0.2,
        )

        # Surface narrative content if present
        if resp.content:
            emit("selector_thought", {
                "iter_n": iter_n, "step": step, "content": resp.content,
            })

        if not resp.tool_calls:
            # No tool call and no usable content — break and coerce
            break

        # Append assistant message (with tool_calls) for context
        messages.append({
            "role": "assistant",
            "content": resp.content or "",
            "tool_calls": [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.name,
                              "arguments": json.dumps(tc.arguments)}}
                for tc in resp.tool_calls
            ],
        })

        # Process each tool call (usually 1)
        for tc in resp.tool_calls:
            steps_used += 1
            tools_called[tc.name] = tools_called.get(tc.name, 0) + 1
            tool_result = await dispatch_tool(
                registry=registry, name=tc.name, arguments=tc.arguments, context=context,
            )
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(tool_result),
            })

            if tc.name == "final_picks" and tool_result.get("terminating"):
                final_args = tool_result
                break

        if final_args is not None:
            break

    # Coercion path: hit step budget without final_picks (Q8-B)
    if final_args is None:
        coerced = True
        emit("step_budget_exceeded", {"iter_n": iter_n, "steps_used": steps_used})

        coerce_msg = (
            "Step budget exhausted. Emit final_picks now with whatever you have. "
            "Partial research is OK. Use only the final_picks tool."
        )
        messages.append({"role": "user", "content": coerce_msg})
        final_only = ToolRegistry(tools=[t for t in registry.tools if t.name == "final_picks"])

        resp = await client.complete_with_tools(
            model, messages=messages,
            tools=final_only.tool_definitions_list(),
            tool_choice={"type": "function", "function": {"name": "final_picks"}},
            system=SYSTEM_PROMPT, max_tokens=4000, temperature=0.0,
        )
        if resp.tool_calls:
            for tc in resp.tool_calls:
                if tc.name == "final_picks":
                    tool_result = await dispatch_tool(
                        registry=registry, name="final_picks",
                        arguments=tc.arguments, context=context,
                    )
                    if tool_result.get("terminating"):
                        final_args = tool_result
                        break

    if final_args is None:
        # Total fall-through. Caller should fall back to archetype defaults.
        return AgenticSelectorResult(
            picks=[], research_trace={},
            steps_used=steps_used,
            tools_called=tools_called,
            picks_kind_breakdown={"atomic": 0, "composed": 0},
            coerced=coerced,
        )

    picks = final_args.get("picks", [])
    breakdown = {"atomic": 0, "composed": 0}
    for p in picks:
        breakdown[p.get("kind", "atomic")] = breakdown.get(p.get("kind", "atomic"), 0) + 1

    return AgenticSelectorResult(
        picks=picks,
        research_trace=final_args.get("research_trace", {}),
        steps_used=steps_used,
        tools_called=tools_called,
        picks_kind_breakdown=breakdown,
        coerced=coerced,
    )
