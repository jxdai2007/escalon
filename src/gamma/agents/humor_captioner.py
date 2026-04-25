"""Agent 1 — Solo humor captioner. DESIGN §7.1.

Single-block LLM caption on a NY-cartoon scene description. Expected diagnosis:
single-block architecture, no critique loop, no multi-sample aggregation. Meta-selector
should suggest `self-consistency` + `critic-insert` + `prompt-rewrite`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import AGENT_BLOCK_MODEL
from ..eval.client import LLMClient
from .base import AgentSpec, Block, Trace, TraceStep, register_runner

HUMOR_TASK = (
    "Write a single funny caption for a New Yorker cartoon. One line. No quotes, "
    "no preamble, no hashtags. The caption should make a reader smile on first read."
)


def build_spec(model: str = AGENT_BLOCK_MODEL) -> AgentSpec:
    """Default humor-captioner spec — one block, one model."""
    return AgentSpec(
        agent_id="humor",
        archetype="solo",
        task_description=HUMOR_TASK,
        blocks=[
            Block(
                id="captioner",
                name="captioner",
                prompt=(
                    "You are a New Yorker caption contest winner. Given a scene, write "
                    "ONE short, witty caption. No explanations. No quote marks."
                ),
                model=model,
                max_tokens=80,
                temperature=0.8,
            )
        ],
        meta={"rubric_key": "humor"},
    )


def format_scene(row: dict[str, Any]) -> str:
    """Render a humor_nyer.jsonl row as a scene description for the captioner."""
    parts = []
    if canny := row.get("canny"):
        parts.append(f"Scene: {canny}")
    if uncanny := row.get("uncanny"):
        parts.append(f"Unusual: {uncanny}")
    if loc := row.get("location"):
        parts.append(f"Setting: {loc}")
    if entities := row.get("entities"):
        parts.append(f"Characters: {', '.join(entities) if isinstance(entities, list) else entities}")
    return "\n".join(parts)


@register_runner("humor")
async def run_humor(spec: AgentSpec, input_row: dict[str, Any]) -> Trace:
    """Execute the humor captioner on one cartoon row.

    Iterates spec.blocks so strategy-inserted blocks (is_summarizer, is_critic) work.
    input_row keys: canny, uncanny, location, entities, contest_number.
    """
    from .executor import execute_block

    client = LLMClient()
    scene = format_scene(input_row)
    context = f"{scene}\n\nWrite one funny caption:"
    steps: list[TraceStep] = []
    last_output = ""

    for block in spec.blocks:
        if block.meta.get("is_summarizer"):
            res = await execute_block(block, context, client=client,
                                       task_description=spec.task_description)
            if res.output.strip() and res.output.strip() != "NO_CONTEXT":
                context = res.output
            steps.append(TraceStep(block.id, block.name, context[:240], res.output[:240],
                                    meta={"kind": "summarizer"}))
            continue

        if block.meta.get("is_critic"):
            critic_input = (
                f"TASK:\n{spec.task_description}\n\nOUTPUT TO REVIEW:\n{last_output}\n\n"
                "Return JSON {\"verdict\":\"ok\"|\"flag\",\"suggestion\":\"...\"}."
            )
            res = await execute_block(block, critic_input, client=client,
                                       task_description=spec.task_description)
            steps.append(TraceStep(block.id, block.name, last_output[:240], res.output[:240],
                                    meta={"kind": "critic"}))
            # Optional revision on flag
            if block.meta.get("behavior") == "revise_if_flagged" and "flag" in res.output.lower()[:200]:
                target_id = block.meta.get("critiques_block_id")
                target = next((b for b in spec.blocks if b.id == target_id), None)
                if target is not None:
                    revise_input = (
                        f"{context}\n\nPREVIOUS CAPTION: {last_output}\n"
                        f"CRITIC FEEDBACK: {res.output}\nWrite a revised caption."
                    )
                    rev = await execute_block(target, revise_input, client=client,
                                               task_description=spec.task_description)
                    last_output = rev.output.strip().strip('"').strip("'")
                    steps.append(TraceStep(target.id, f"{target.name}_revised",
                                            res.output[:240], last_output,
                                            meta={"kind": "revision"}))
            continue

        # Regular LLM block
        res = await execute_block(block, context, client=client,
                                   task_description=spec.task_description)
        last_output = res.output.strip().strip('"').strip("'")
        steps.append(TraceStep(block.id, block.name, context[:240], last_output,
                                meta={"kind": "llm", "sc_samples": len(res.samples),
                                       "refine_iters": len(res.iterations)}))

    return Trace(
        agent_id=spec.agent_id,
        input=input_row,
        steps=steps,
        final_output=last_output,
        meta={"contest_number": input_row.get("contest_number")},
    )


def load_batch(path: str | Path) -> list[dict[str, Any]]:
    """Load humor_nyer.jsonl into a list of dicts."""
    rows: list[dict[str, Any]] = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows
