"""Combined spec + rubric inference.

Given a description + optional values_text + good/bad examples, one LLM call
returns:
  - AgentSpec fields (block_prompt, model, max_tokens, temperature, task_description)
  - Rubric (3-6 criteria with names, descriptions, weights summing to 1.0)
  - 3-5 LLM-generated calibration intermediates (input, output pairs)

Falls back to a templated default on parse failure — never raises.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from ..config import RUBRIC_JUDGE_MODEL
from ..eval.client import LLMClient


_INFERENCE_SYSTEM = (
    "You are an evaluation expert helping a user set up an AI agent optimization run. "
    "Given a free-text description of the agent the user wants to build, plus optionally "
    "what they value, examples they like, and examples they don't like, produce strict JSON "
    'with three top-level keys: "spec", "rubric", "calibration_seed_intermediates". '
    "No preamble, no code fences."
)

_INFERENCE_PROMPT_TEMPLATE = """USER'S AGENT DESCRIPTION:
{description}

{values_block}{good_block}{bad_block}
Produce a JSON object with this exact schema:

{{
  "spec": {{
    "block_prompt": "<system prompt for the agent — concise, mention any constraints from the description>",
    "model": "openrouter/anthropic/claude-sonnet-4-5",
    "max_tokens": <int 40-1024 based on task type>,
    "temperature": <float 0.0 for verifiable, 0.7-0.9 for creative>,
    "task_description": "<one-line summary of what the agent does given each input>"
  }},
  "rubric": {{
    "criteria": [
      {{"name": "<snake_case>", "description": "<1-2 sentences>", "weight": <float>}},
      ...
    ]
  }},
  "calibration_seed_intermediates": [
    {{"input": "<plausible input>", "output": "<plausible mid-quality output>"}},
    ...
  ]
}}

Constraints:
- 3-6 criteria, weights MUST sum to exactly 1.0 (we will normalize but get close).
- If the user provided value-criteria text or good/bad examples, criteria MUST reflect them.
- Use snake_case for criterion names.
- Calibration intermediates: 3-5 items at varying quality (not just escalon^5 or escalon^1 extremes).
- Do NOT bake the user's good_examples into block_prompt — those are passed separately at runtime.
- block_prompt should be a system prompt: "You are a [...] who [...]. Constraints: [...]. Output format: [...]."
- Strict JSON only. No code fences, no extra text."""


_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)
_JSON_OBJ_RE = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class InferredOnboardingPayload:
    spec: dict[str, Any]
    rubric: dict[str, Any]
    calibration_seed_intermediates: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)


def _build_inference_messages(
    *,
    description: str,
    values_text: str | None,
    good_examples: list[str] | None,
    bad_examples: list[str] | None,
) -> list[dict[str, str]]:
    values_block = ""
    if values_text and values_text.strip():
        values_block = f"\nWHAT THE USER VALUES MOST:\n{values_text.strip()}\n"
    good_block = ""
    if good_examples:
        rendered = "\n".join(f"- {e}" for e in good_examples if e and e.strip())
        if rendered:
            good_block = f"\nEXAMPLES THE USER LIKES:\n{rendered}\n"
    bad_block = ""
    if bad_examples:
        rendered = "\n".join(f"- {e}" for e in bad_examples if e and e.strip())
        if rendered:
            bad_block = f"\nEXAMPLES THE USER DOES NOT LIKE:\n{rendered}\n"

    user_msg = _INFERENCE_PROMPT_TEMPLATE.format(
        description=description.strip(),
        values_block=values_block,
        good_block=good_block,
        bad_block=bad_block,
    )
    return [
        {"role": "system", "content": _INFERENCE_SYSTEM},
        {"role": "user", "content": user_msg},
    ]


def _parse_inference_response(raw: str) -> InferredOnboardingPayload:
    """Extract and validate the structured payload. Raises ValueError on unfixable parse issues."""
    fence_match = _CODE_FENCE_RE.search(raw)
    text = fence_match.group(1) if fence_match else raw

    obj_match = _JSON_OBJ_RE.search(text)
    if not obj_match:
        raise ValueError("no JSON object found in response")
    try:
        data = json.loads(obj_match.group(0))
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid JSON: {e}") from e

    if not isinstance(data.get("spec"), dict):
        raise ValueError("missing or invalid 'spec' key")
    if not isinstance(data.get("rubric"), dict):
        raise ValueError("missing or invalid 'rubric' key")

    spec = data["spec"]
    spec.setdefault("model", RUBRIC_JUDGE_MODEL)
    spec.setdefault("max_tokens", 256)
    spec.setdefault("temperature", 0.7)
    spec.setdefault("task_description", "")
    if not spec.get("block_prompt"):
        raise ValueError("spec.block_prompt missing or empty")

    rubric = data["rubric"]
    raw_criteria = rubric.get("criteria")
    if not isinstance(raw_criteria, list) or len(raw_criteria) < 1:
        raise ValueError("rubric.criteria must be a non-empty list")

    criteria: list[dict[str, Any]] = []
    for c in raw_criteria:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name", "")).strip()
        description = str(c.get("description", "")).strip()
        try:
            weight = float(c.get("weight", 0.0))
        except (TypeError, ValueError):
            weight = 0.0
        if name and description and weight > 0:
            criteria.append({"name": name, "description": description, "weight": weight})
    if len(criteria) < 1:
        raise ValueError("no valid criteria after parsing")

    total = sum(c["weight"] for c in criteria) or 1.0
    criteria = [
        {"name": c["name"], "description": c["description"],
         "weight": round(c["weight"] / total, 6)}
        for c in criteria
    ]

    intermediates_raw = data.get("calibration_seed_intermediates", [])
    intermediates: list[dict[str, Any]] = [
        {"input": str(it.get("input", "")), "output": str(it.get("output", ""))}
        for it in intermediates_raw
        if isinstance(it, dict) and it.get("input") and it.get("output")
    ]

    return InferredOnboardingPayload(
        spec=spec,
        rubric={"criteria": criteria},
        calibration_seed_intermediates=intermediates,
    )


def _fallback_payload(description: str) -> InferredOnboardingPayload:
    """Templated default when the LLM call fails or input is empty."""
    desc = description.strip() if description else "an assistant task"
    return InferredOnboardingPayload(
        spec={
            "block_prompt": (
                f"You are an assistant whose job is: {desc}. "
                "Produce the requested output directly. No preamble, no explanations."
            ),
            "model": RUBRIC_JUDGE_MODEL,
            "max_tokens": 256,
            "temperature": 0.7,
            "task_description": desc,
        },
        rubric={
            "criteria": [
                {"name": "correctness",      "description": "Does the output address the input correctly and completely?", "weight": 0.4},
                {"name": "clarity",          "description": "Is the output clear and unambiguous?", "weight": 0.3},
                {"name": "appropriateness",  "description": "Is the tone and format appropriate for the task?", "weight": 0.3},
            ]
        },
        calibration_seed_intermediates=[],
        warnings=[
            "spec inference fell back to a templated default — LLM call failed, "
            "input was empty, or response was invalid JSON",
        ],
    )


async def infer_spec_and_rubric(
    *,
    description: str,
    values_text: str | None = None,
    good_examples: list[str] | None = None,
    bad_examples: list[str] | None = None,
    client: Any = None,
    model: str = RUBRIC_JUDGE_MODEL,
) -> InferredOnboardingPayload:
    """One LLM call -> AgentSpec fields + Rubric + calibration seeds. Never raises."""
    if not description or not description.strip():
        return _fallback_payload(description or "")

    if client is None:
        client = LLMClient()

    messages = _build_inference_messages(
        description=description,
        values_text=values_text,
        good_examples=good_examples,
        bad_examples=bad_examples,
    )

    try:
        raw = await client.complete(model, messages, max_tokens=2000, temperature=0.0)
    except Exception:  # noqa: BLE001
        return _fallback_payload(description)

    try:
        return _parse_inference_response(raw)
    except (ValueError, KeyError):
        return _fallback_payload(description)
