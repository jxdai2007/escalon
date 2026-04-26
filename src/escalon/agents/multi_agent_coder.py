"""Agent 2 — Multi-agent coder on HumanEval. DESIGN §7.2.

Three blocks in sequence:
  planner (Sonnet) → coder (Sonnet) → tester (Sonnet)

Tester runs the HumanEval unit tests and optionally requests one revision. Expected
diagnosis: 60-70% blame on coder block, planner verbose, tester often redundant.
Meta-selector should pick block-optimize on coder + prompt-rewrite on planner +
context-compress between blocks.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import AGENT_BLOCK_MODEL
from ..eval.client import LLMClient
from ..eval.code_exec import run_humaneval
from .base import AgentSpec, Block, Trace, TraceStep, register_runner

CODER_TASK = (
    "Solve each HumanEval problem by producing Python code that passes the hidden "
    "unit tests. Follow the function signature exactly."
)


def build_spec(model: str = AGENT_BLOCK_MODEL, max_revisions: int = 1) -> AgentSpec:
    return AgentSpec(
        agent_id="coder",
        archetype="multi-agent",
        task_description=CODER_TASK,
        blocks=[
            Block(
                id="planner",
                name="planner",
                prompt=(
                    "You are a planning step. Given a HumanEval problem (function signature "
                    "and docstring), produce a BRIEF plan: inputs, outputs, edge cases, "
                    "algorithm in 2-4 bullet points. No code."
                ),
                model=model,
                max_tokens=400,
                temperature=0.2,
            ),
            Block(
                id="coder",
                name="coder",
                prompt=(
                    "You are the coder. Given a problem and a plan, write ONE Python function "
                    "that solves it. Output ONLY the function definition — no prose, no "
                    "markdown fences, no explanation."
                ),
                model=model,
                max_tokens=800,
                temperature=0.0,
            ),
            Block(
                id="tester",
                name="tester",
                prompt=(
                    "You are the tester. Given the function and the failing test output (if "
                    "any), return JSON {\"verdict\":\"pass\"|\"fail\", \"suggestion\":\"...\"}. "
                    "Keep the suggestion to one sentence."
                ),
                model=model,
                max_tokens=300,
                temperature=0.0,
            ),
        ],
        meta={"rubric_key": "coder", "max_revisions": max_revisions},
    )


_CODE_FENCE = re.compile(r"```(?:python)?\s*(.*?)```", re.DOTALL)


def _extract_code(raw: str) -> str:
    """Strip markdown fences if the coder returned fenced code."""
    m = _CODE_FENCE.search(raw)
    return (m.group(1) if m else raw).strip()


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _find_summarizer_before(spec: AgentSpec, target_id: str) -> Block | None:
    """Return the most recent is_summarizer block that targets `target_id`, if any."""
    for b in spec.blocks:
        if b.meta.get("is_summarizer") and b.meta.get("summarizes_for_block_id") == target_id:
            return b
    return None


def _find_critic_of(spec: AgentSpec, target_id: str) -> Block | None:
    """Return an is_critic block that critiques `target_id`, if any."""
    for b in spec.blocks:
        if b.meta.get("is_critic") and b.meta.get("critiques_block_id") == target_id:
            return b
    return None


def _parse_tester(raw: str) -> tuple[str, str]:
    """Return (verdict, suggestion)."""
    try:
        m = _JSON_RE.search(raw)
        if m:
            obj = json.loads(m.group(0))
            return str(obj.get("verdict", "fail")).lower(), str(obj.get("suggestion", ""))[:240]
    except (json.JSONDecodeError, ValueError):
        pass
    # Fallback: word scan.
    r = raw.lower()
    if "pass" in r and "fail" not in r:
        return "pass", raw[:240]
    return "fail", raw[:240]


@register_runner("coder")
async def run_coder(spec: AgentSpec, input_row: dict[str, Any]) -> Trace:
    """Execute planner → coder → tester pipeline on one HumanEval row.

    Blocks are looked up by id (robust to strategy-inserted summarizers/critics in the
    middle — those are summarised below). Each core block runs through `execute_block`
    so self_consistency / self_refine meta flags take effect.

    input_row keys: task_id, prompt, canonical_solution, test, entry_point.
    """
    from .executor import execute_block

    client = LLMClient()
    by_id = {b.id: b for b in spec.blocks}
    planner, coder, tester = by_id["planner"], by_id["coder"], by_id["tester"]

    problem = input_row["prompt"]
    test_suite = input_row["test"]
    entry_point = input_row["entry_point"]

    steps: list[TraceStep] = []

    # --- 1) planner
    plan_res = await execute_block(
        planner,
        f"PROBLEM:\n{problem}\n\nProduce the brief plan.",
        client=client, task_description=spec.task_description,
    )
    plan = plan_res.output
    steps.append(TraceStep(planner.id, planner.name, problem[:240], plan[:240],
                            meta={"sc": len(plan_res.samples), "refine": len(plan_res.iterations)}))

    # Optional: summarizer inserted between planner and coder (context-compress)
    summarizer = _find_summarizer_before(spec, "coder")
    if summarizer is not None:
        sum_res = await execute_block(
            summarizer, f"PLAN:\n{plan}", client=client,
            task_description=spec.task_description,
        )
        if sum_res.output.strip() and sum_res.output.strip() != "NO_CONTEXT":
            plan = sum_res.output
        steps.append(TraceStep(summarizer.id, summarizer.name, "plan", plan[:240],
                                meta={"kind": "summarizer"}))

    # --- 2) coder
    code_res = await execute_block(
        coder,
        f"PROBLEM:\n{problem}\n\nPLAN:\n{plan}\n\nReturn only the Python function.",
        client=client, task_description=spec.task_description,
    )
    code = _extract_code(code_res.output)
    steps.append(TraceStep(coder.id, coder.name, plan[:240], code[:240],
                            meta={"sc": len(code_res.samples), "refine": len(code_res.iterations)}))

    # Optional: critic inserted after coder (critic-insert)
    critic = _find_critic_of(spec, "coder")
    if critic is not None:
        critic_res = await execute_block(
            critic,
            f"PROBLEM:\n{problem}\n\nCANDIDATE:\n{code}\n\nReturn JSON {{\"verdict\":\"ok\"|\"flag\",\"suggestion\":\"...\"}}",
            client=client, task_description=spec.task_description,
        )
        steps.append(TraceStep(critic.id, critic.name, code[:240], critic_res.output[:240],
                                meta={"kind": "critic"}))

    # --- Ground-truth execute; tester observes.
    exec_res = run_humaneval(problem, code, test_suite, entry_point)
    passed = exec_res.passed

    # --- 3) tester (observing)
    tester_in = (
        f"PROBLEM:\n{problem}\n\nFUNCTION:\n{code}\n\nTEST-OUTPUT:\n"
        f"{'PASS' if passed else exec_res.error[:600]}"
    )
    verdict_res = await execute_block(
        tester, tester_in, client=client, task_description=spec.task_description,
    )
    verdict, suggestion = _parse_tester(verdict_res.output)
    steps.append(TraceStep(tester.id, tester.name, code[:240], verdict_res.output[:240],
                            meta={"verdict": verdict, "suggestion": suggestion[:160],
                                  "gt_passed": passed}))

    max_revs = int(spec.meta.get("max_revisions", 1))
    if not passed and max_revs > 0:
        revise_res = await execute_block(
            coder,
            f"PROBLEM:\n{problem}\n\nPREVIOUS FUNCTION (failed):\n{code}\n\n"
            f"FAILURE:\n{exec_res.error[:600]}\n\nSUGGESTION:\n{suggestion}\n\n"
            "Return ONLY the fixed function.",
            client=client, task_description=spec.task_description,
        )
        revised = _extract_code(revise_res.output)
        steps.append(TraceStep(coder.id, f"{coder.name}_rev1", "fail-retry", revised[:240]))
        exec_res = run_humaneval(problem, revised, test_suite, entry_point)
        passed = exec_res.passed
        code = revised

    return Trace(
        agent_id=spec.agent_id,
        input=input_row,
        steps=steps,
        final_output=code,
        passed=passed,
        meta={
            "task_id": input_row.get("task_id"),
            "entry_point": entry_point,
            "exec_error": exec_res.error if not passed else "",
            "exec_timed_out": exec_res.timed_out,
        },
    )


def load_batch(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows
