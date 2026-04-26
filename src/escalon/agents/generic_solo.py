"""Generic solo single-block agent runner.

Used by custom (user-described) loops where the agent is a single LLM call
with a user-supplied system prompt. Mirrors humor_captioner's runner shape so
existing strategies (prompt-rewrite, self-consistency, critic-insert,
self-refine, context-compress) work without modification.

Input row contract: ``{"input": "<prompt text>", "expected": "<optional ref>"}``.

Style examples (few-shot anchors of the user's taste) live on
``spec.meta["style_examples"]: list[str]`` and the runner prepends them to the
user content as "EXAMPLES YOU LIKE" — keeping them out of ``block.prompt`` so
prompt-rewrite mutations don't clobber them.
"""

from __future__ import annotations

from typing import Any

from ..config import AGENT_BLOCK_MODEL
from ..eval.client import LLMClient
from .base import AgentSpec, Block, Trace, TraceStep, register_runner
from .executor import execute_block

GENERIC_SOLO_AGENT_ID = "solo_generic"
GENERIC_PIPELINE_AGENT_ID = "pipeline_generic"


def build_generic_solo_spec(
    *,
    task_description: str,
    block_prompt: str,
    model: str | None = None,
    style_examples: list[str] | None = None,
    max_tokens: int = 256,
    temperature: float = 0.7,
) -> AgentSpec:
    """Build a single-block solo AgentSpec for a user-described agent."""
    spec_meta: dict[str, Any] = {}
    if style_examples:
        spec_meta["style_examples"] = list(style_examples)
    return AgentSpec(
        agent_id=GENERIC_SOLO_AGENT_ID,
        archetype="solo",
        task_description=task_description,
        blocks=[
            Block(
                id="block0",
                name="generator",
                prompt=block_prompt,
                model=model or AGENT_BLOCK_MODEL,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        ],
        meta=spec_meta,
    )


def _format_input(row: dict[str, Any], style_examples: list[str] | None) -> str:
    parts: list[str] = []
    if style_examples:
        rendered = "\n".join(f"- {e}" for e in style_examples if e and e.strip())
        if rendered:
            parts.append("EXAMPLES YOU LIKE (match this style):\n" + rendered)
    user_in = row.get("input")
    if isinstance(user_in, str) and user_in.strip():
        parts.append(f"INPUT:\n{user_in.strip()}")
    elif user_in is not None:
        parts.append(f"INPUT:\n{user_in}")
    parts.append("Produce the output:")
    return "\n\n".join(parts)


@register_runner(GENERIC_SOLO_AGENT_ID)
async def run_generic_solo(spec: AgentSpec, input_row: dict[str, Any]) -> Trace:
    """Execute a single-block solo agent on one row.

    Iterates spec.blocks so strategy-inserted blocks (is_summarizer, is_critic) work.
    """
    client = LLMClient()
    style_examples = spec.meta.get("style_examples") if isinstance(spec.meta, dict) else None
    context = _format_input(input_row, style_examples)
    steps: list[TraceStep] = []
    last_output = ""

    for block in spec.blocks:
        if block.meta.get("is_summarizer"):
            res = await execute_block(
                block, context, client=client,
                task_description=spec.task_description,
            )
            if res.output.strip() and res.output.strip() != "NO_CONTEXT":
                context = res.output
            steps.append(TraceStep(
                block.id, block.name, context[:240], res.output[:240],
                meta={"kind": "summarizer"},
            ))
            continue

        if block.meta.get("is_critic"):
            critic_input = (
                f"TASK:\n{spec.task_description}\n\nOUTPUT TO REVIEW:\n{last_output}\n\n"
                'Return JSON {"verdict":"ok"|"flag","suggestion":"..."}.'
            )
            res = await execute_block(
                block, critic_input, client=client,
                task_description=spec.task_description,
            )
            steps.append(TraceStep(
                block.id, block.name, last_output[:240], res.output[:240],
                meta={"kind": "critic"},
            ))
            if (
                block.meta.get("behavior") == "revise_if_flagged"
                and "flag" in res.output.lower()[:200]
            ):
                target_id = block.meta.get("critiques_block_id")
                target = next((b for b in spec.blocks if b.id == target_id), None)
                if target is not None:
                    revise_input = (
                        f"{context}\n\nPREVIOUS OUTPUT: {last_output}\n"
                        f"CRITIC FEEDBACK: {res.output}\nWrite a revised output."
                    )
                    rev = await execute_block(
                        target, revise_input, client=client,
                        task_description=spec.task_description,
                    )
                    last_output = rev.output.strip().strip('"').strip("'")
                    steps.append(TraceStep(
                        target.id, f"{target.name}_revised",
                        res.output[:240], last_output,
                        meta={"kind": "revision"},
                    ))
            continue

        res = await execute_block(
            block, context, client=client,
            task_description=spec.task_description,
        )
        last_output = res.output.strip().strip('"').strip("'")
        steps.append(TraceStep(
            block.id, block.name, context[:240], last_output,
            meta={
                "kind": "llm",
                "sc_samples": len(res.samples),
                "refine_iters": len(res.iterations),
            },
        ))

    return Trace(
        agent_id=spec.agent_id,
        input=input_row,
        steps=steps,
        final_output=last_output,
        meta={},
    )


@register_runner(GENERIC_PIPELINE_AGENT_ID)
async def run_generic_pipeline(spec: AgentSpec, input_row: dict[str, Any]) -> Trace:
    """Execute a user-defined multi-block pipeline on one row.

    Block 0 receives original input (+ style examples prepended).
    Block N (N>0) receives block N-1's output as user content.
    Unlike run_generic_solo, no special-casing of is_summarizer/is_critic.
    """
    client = LLMClient()
    style_examples = spec.meta.get("style_examples") if isinstance(spec.meta, dict) else None
    steps: list[TraceStep] = []
    last_output = ""

    for i, block in enumerate(spec.blocks):
        content = _format_input(input_row, style_examples) if i == 0 else last_output
        res = await execute_block(
            block, content, client=client,
            task_description=spec.task_description,
        )
        steps.append(TraceStep(
            block.id, block.name, content[:240], res.output[:240],
        ))
        last_output = res.output

    return Trace(
        agent_id=spec.agent_id,
        input=input_row,
        steps=steps,
        final_output=last_output,
        meta={},
    )


def spec_to_dict(spec: AgentSpec) -> dict[str, Any]:
    """Encode an AgentSpec -> JSON-serializable dict (round-trips with spec_from_dict)."""
    return {
        "agent_id": spec.agent_id,
        "archetype": spec.archetype,
        "task_description": spec.task_description,
        "blocks": [
            {
                "id": b.id, "name": b.name, "prompt": b.prompt, "model": b.model,
                "max_tokens": b.max_tokens, "temperature": b.temperature,
                "meta": dict(b.meta),
            }
            for b in spec.blocks
        ],
        "tools": list(spec.tools),
        "meta": dict(spec.meta),
    }


def spec_from_dict(data: dict[str, Any]) -> AgentSpec:
    """Reconstruct an AgentSpec from a spec_to_dict payload."""
    blocks = [
        Block(
            id=b["id"], name=b["name"], prompt=b["prompt"], model=b["model"],
            max_tokens=int(b.get("max_tokens", 1024)),
            temperature=float(b.get("temperature", 0.0)),
            meta=dict(b.get("meta", {})),
        )
        for b in data.get("blocks", [])
    ]
    return AgentSpec(
        agent_id=data.get("agent_id", GENERIC_PIPELINE_AGENT_ID),
        archetype=data.get("archetype", "solo"),
        task_description=data.get("task_description", ""),
        blocks=blocks,
        tools=list(data.get("tools", [])),
        meta=dict(data.get("meta", {})),
    )
