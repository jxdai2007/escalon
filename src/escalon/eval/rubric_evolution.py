"""Gentle rubric evolution — rewrite drifted criterion descriptions on layer-boundary.

Triggered when council vs rubric drift > threshold across >= min_count traces in a
layer (see eval/drift.py). The LLM rewrites the affected criterion descriptions
using council seat rationales as evidence, preserves untouched criteria, and the
output is normalized to weights summing 1.0.

Falls back to the previous rubric on parse failure — never raises.
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..api.models import Rubric, RubricCriterion
from ..config import RUBRIC_JUDGE_MODEL
from ..eval.client import LLMClient


_EVOLUTION_SYSTEM = (
    "You are an evaluation expert refining a rubric on the fly. The council of judges "
    "has consistently scored the agent differently from the rubric judge on certain "
    "criteria. Your job is to rewrite the descriptions of the drifted criteria so the "
    "rubric judge will align with the council's reasoning, while leaving untouched "
    "criteria stable. Return STRICT JSON with the full criteria list — no preamble, "
    "no code fences."
)

_EVOLUTION_PROMPT_TEMPLATE = """PRIOR RUBRIC:
{prior_block}

DRIFTED CRITERIA (council disagreed with rubric on these):
{drifted_block}

COUNCIL SEAT RATIONALES (evidence for the drift):
{rationales_block}

Produce STRICT JSON with this schema. Keep ALL criteria in the output (including
non-drifted ones unchanged); rewrite only the descriptions for drifted criteria,
incorporating the council's reasoning. Weights MUST sum to 1.0 (we will normalize):

{{
  "criteria": [
    {{"name": "<snake_case>", "description": "<1-2 sentences>", "weight": <float>}},
    ...
  ]
}}

Constraints:
- Keep criterion NAMES stable (no rename).
- Only the descriptions of drifted criteria change.
- Untouched criteria's description and weight stay verbatim.
- Output ONLY the JSON object — no prose, no code fences."""


_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)
_JSON_OBJ_RE = re.compile(r"\{.*\}", re.DOTALL)


def _build_evolution_messages(
    *,
    prev_rubric: Rubric,
    drifted: list[str],
    rationales: dict[str, list[str]],
) -> list[dict[str, str]]:
    prior_lines = "\n".join(
        f"- {c.name} (weight={c.weight:.2f}): {c.description}"
        for c in prev_rubric.criteria
    )
    drifted_block = "\n".join(f"- {n}" for n in drifted) if drifted else "(none)"
    rationales_block = ""
    for name in drifted:
        items = rationales.get(name, [])
        if not items:
            continue
        rendered = "\n".join(f"  - {r}" for r in items)
        rationales_block += f"{name}:\n{rendered}\n"
    if not rationales_block:
        rationales_block = "(no rationales available)"
    user = _EVOLUTION_PROMPT_TEMPLATE.format(
        prior_block=prior_lines,
        drifted_block=drifted_block,
        rationales_block=rationales_block,
    )
    return [
        {"role": "system", "content": _EVOLUTION_SYSTEM},
        {"role": "user", "content": user},
    ]


def _parse_evolved_rubric(raw: str) -> Rubric | None:
    """Extract + validate the evolved rubric. Returns None on parse failure."""
    fence = _CODE_FENCE_RE.search(raw)
    text = fence.group(1) if fence else raw
    obj_match = _JSON_OBJ_RE.search(text)
    if not obj_match:
        return None
    try:
        data = json.loads(obj_match.group(0))
    except json.JSONDecodeError:
        return None

    raw_criteria = data.get("criteria")
    if not isinstance(raw_criteria, list) or not raw_criteria:
        return None

    criteria: list[RubricCriterion] = []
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
            criteria.append(RubricCriterion(
                name=name, description=description, weight=weight,
            ))
    if not criteria:
        return None

    total = sum(c.weight for c in criteria) or 1.0
    criteria = [
        RubricCriterion(name=c.name, description=c.description,
                        weight=round(c.weight / total, 6))
        for c in criteria
    ]
    return Rubric(criteria=criteria)


_RADICAL_SYSTEM = (
    "You are an evaluation expert performing a RADICAL rubric overhaul. The agent "
    "has plateaued — current rubric is not capturing what users actually want. "
    "Propose a substantially different rubric: rename criteria, add missing ones, "
    "drop redundant ones, reweight aggressively. Use council rationales + plateau "
    "evidence to justify the new shape. Return STRICT JSON — no preamble, no fences."
)

_RADICAL_PROMPT_TEMPLATE = """PRIOR RUBRIC (which has plateaued):
{prior_block}

PLATEAU EVIDENCE — recent failure rationales from council:
{rationales_block}

VALUES + STYLE PROFILE (what the user actually wants):
{values_block}

Produce STRICT JSON. You MAY rename/add/drop criteria. Aim for 3-6 total. Weights
MUST sum to 1.0 (we'll normalize). Each description should be 1-2 actionable sentences:

{{
  "criteria": [
    {{"name": "<snake_case>", "description": "<1-2 sentences>", "weight": <float>}},
    ...
  ],
  "rationale": "<1-2 sentence justification of the overhaul>"
}}"""


def _build_radical_messages(
    *,
    prev_rubric: Rubric,
    rationales: list[str],
    values_text: str | None,
) -> list[dict[str, str]]:
    prior_lines = "\n".join(
        f"- {c.name} (weight={c.weight:.2f}): {c.description}"
        for c in prev_rubric.criteria
    )
    rendered = "\n".join(f"- {r}" for r in rationales[:20]) if rationales else "(no rationales available)"
    values = values_text.strip() if values_text else "(none provided)"
    user = _RADICAL_PROMPT_TEMPLATE.format(
        prior_block=prior_lines,
        rationales_block=rendered,
        values_block=values,
    )
    return [
        {"role": "system", "content": _RADICAL_SYSTEM},
        {"role": "user", "content": user},
    ]


def _parse_radical_proposal(raw: str) -> tuple[Rubric | None, str]:
    """Returns (proposed_rubric, rationale_text). Rubric is None on parse failure."""
    fence = _CODE_FENCE_RE.search(raw)
    text = fence.group(1) if fence else raw
    obj_match = _JSON_OBJ_RE.search(text)
    if not obj_match:
        return None, ""
    try:
        data = json.loads(obj_match.group(0))
    except json.JSONDecodeError:
        return None, ""

    rationale = str(data.get("rationale", "")).strip()
    raw_criteria = data.get("criteria")
    if not isinstance(raw_criteria, list) or not raw_criteria:
        return None, rationale

    criteria: list[RubricCriterion] = []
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
            criteria.append(RubricCriterion(name=name, description=description, weight=weight))
    if not criteria:
        return None, rationale

    total = sum(c.weight for c in criteria) or 1.0
    criteria = [
        RubricCriterion(name=c.name, description=c.description,
                        weight=round(c.weight / total, 6))
        for c in criteria
    ]
    return Rubric(criteria=criteria), rationale


async def evolve_rubric_radical(
    *,
    prev_rubric: Rubric,
    rationales: list[str],
    values_text: str | None = None,
    client: Any = None,
    model: str = RUBRIC_JUDGE_MODEL,
) -> tuple[Rubric, str]:
    """Propose a radically different rubric for plateau escape.

    Returns (proposed_rubric, rationale). Falls back to prev_rubric on LLM/parse
    failure with rationale="LLM unavailable or parse failed". Never raises.
    """
    if client is None:
        client = LLMClient()

    messages = _build_radical_messages(
        prev_rubric=prev_rubric, rationales=rationales, values_text=values_text,
    )
    try:
        raw = await client.complete(model, messages, max_tokens=2500, temperature=0.4)
    except Exception:  # noqa: BLE001
        return prev_rubric, "LLM unavailable"

    proposed, rationale = _parse_radical_proposal(raw)
    if proposed is None:
        return prev_rubric, rationale or "parse_failed"
    return proposed, rationale


async def evolve_rubric_gentle(
    *,
    prev_rubric: Rubric,
    drifted: list[str],
    rationales: dict[str, list[str]],
    client: Any = None,
    model: str = RUBRIC_JUDGE_MODEL,
) -> Rubric:
    """Rewrite drifted criterion descriptions using council rationales as evidence.

    Falls back to prev_rubric on LLM error or parse failure. Never raises.
    """
    if not drifted:
        return prev_rubric

    if client is None:
        client = LLMClient()

    messages = _build_evolution_messages(
        prev_rubric=prev_rubric, drifted=drifted, rationales=rationales,
    )

    try:
        raw = await client.complete(model, messages, max_tokens=2000, temperature=0.0)
    except Exception:  # noqa: BLE001
        return prev_rubric

    parsed = _parse_evolved_rubric(raw)
    return parsed if parsed is not None else prev_rubric
