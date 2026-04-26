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
from pathlib import Path
from typing import Any

from ..bakeoff.explorer import heuristic_shortlist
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
_RUBRIC_V2_SYSTEM = (
    "You are an evaluation expert. Generate AdaRubric-style evaluation metadata as strict JSON only. "
    "No markdown, no code fences, no commentary."
)

_RUBRIC_V2_PROMPT = """SYNTHESIZED TASK DESCRIPTION:
{task_description}

Return strict JSON with this exact shape:
{{
  "task_family": "<short kebab-case or snake_case family label>",
  "family_rationale": "<1-2 sentence explanation of the family>",
  "rubric": {{
    "criteria": [
      {{
        "name": "<snake_case>",
        "description": "<1-2 sentences>",
        "weight": <positive number>,
        "rationale": "<why this criterion matters for this family>",
        "levels": [
          {{"score": 1, "label": "<short>", "example": "<concrete poor example>"}},
          {{"score": 2, "label": "<short>", "example": "<concrete weak example>"}},
          {{"score": 3, "label": "<short>", "example": "<concrete acceptable example>"}},
          {{"score": 4, "label": "<short>", "example": "<concrete strong example>"}},
          {{"score": 5, "label": "<short>", "example": "<concrete exemplary example>"}}
        ]
      }}
    ]
  }}
}}

Always include these two efficiency criteria alongside the quality criteria.
They reward the agent for being concise and not over-using tools when quality is comparable:

  - name: "token_efficiency"
    description: "Output achieves the goal without excessive token use. Penalize verbose padding, repeated context, or redundant reasoning. Score 5 = lean and efficient; 1 = wasteful with no quality benefit."
    weight: 0.10

  - name: "turn_efficiency"
    description: "Agent reaches the answer in few turns / tool calls. Penalize unnecessary intermediate steps when fewer would suffice. Score 5 = direct path; 1 = circuitous."
    weight: 0.10

When you set weights for the OTHER criteria, scale them so the total still sums to ~1.0 with these two efficiency criteria included (e.g. if you'd normally have 3 quality criteria at 0.33 each, with efficiency they become ~0.267 each + 0.10 + 0.10 = 1.001). You must return exactly 5 criteria total including these two.

Constraints:
- Exactly 5 criteria total (including token_efficiency and turn_efficiency).
- Each criterion must have exactly 5 levels with scores 1,2,3,4,5.
- Use distinct, specific criteria tuned to the task description.
- Weights should sum close to 1.0; we will normalize them.
- Strict JSON only."""

_CALIBRATION_V2_PROMPT = """TASK FAMILY:
{task_family}

SYNTHESIZED TASK DESCRIPTION:
{task_description}

RUBRIC JSON:
{rubric_json}

Generate exactly 3 calibration rows as strict JSON:
{{
  "rows": [
    {{
      "input": "<representative task input>",
      "output": "<plausible strong reference output>",
      "scores": {{
        "<criterion_name>": <integer 1-5>
      }}
    }}
  ]
}}

Constraints:
- Exactly 3 rows.
- Every row must include every rubric criterion in scores.
- Scores must be integers from 1 to 5.
- Make inputs representative of the task description.
- Strict JSON only."""


@dataclass
class InferredOnboardingPayload:
    spec: dict[str, Any]
    rubric: dict[str, Any]
    calibration_seed_intermediates: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)


def _request_value(req: Any, key: str, default: Any = None) -> Any:
    if isinstance(req, dict):
        return req.get(key, default)
    return getattr(req, key, default)


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _join_nonempty(parts: list[str]) -> str:
    return "\n\n".join(part for part in parts if part)


def _task_value(task: Any, key: str, default: Any = None) -> Any:
    if isinstance(task, dict):
        return task.get(key, default)
    return getattr(task, key, default)


def _normalize_weights_exact(criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not criteria:
        return []
    total = sum(float(item["weight"]) for item in criteria) or 1.0
    normalized_values = [round(float(item["weight"]) / total, 6) for item in criteria[:-1]]
    normalized_values.append(1.0 - sum(normalized_values))
    return [
        {
            **item,
            "weight": normalized_values[idx],
        }
        for idx, item in enumerate(criteria)
    ]


def _sanitize_repo_identifier(repo_path: str | None, repo_url: str | None) -> str | None:
    if repo_url:
        return repo_url
    if not repo_path:
        return None
    path = Path(repo_path)
    name = path.name.strip()
    return name or "local-repo"


def _build_codebase_task_signal(repo_path: str | None, repo_url: str | None) -> str:
    repo_root = Path(repo_path) if repo_path else None
    representative_files: list[str] = []
    if repo_root and repo_root.exists():
        try:
            representative_files = [
                str(path.relative_to(repo_root))
                for path in heuristic_shortlist(repo_root, max_files=3)
            ]
        except OSError:
            representative_files = []

    parts = []
    if representative_files:
        parts.append(
            "Representative codebase files: " + ", ".join(representative_files) + "."
        )
    repo_signal = _sanitize_repo_identifier(repo_path, repo_url)
    if repo_signal:
        parts.append(f"Repository signal: {repo_signal}.")
    parts.append(
        "Focus on realistic engineering work such as refactors, bug fixes, test writing, "
        "documentation, feature additions, and code explanations."
    )
    return " ".join(parts)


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
    data = _extract_json_value(raw)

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

    criteria = _normalize_weights_exact(criteria)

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


# Exported so tests can assert efficiency criteria are present in the fallback.
DEFAULT_FALLBACK_RUBRIC: dict[str, Any] = {
    "criteria": [
        {"name": "correctness",      "description": "Does the output address the input correctly and completely?", "weight": 0.32},
        {"name": "clarity",          "description": "Is the output clear and unambiguous?", "weight": 0.24},
        {"name": "appropriateness",  "description": "Is the tone and format appropriate for the task?", "weight": 0.24},
        {"name": "token_efficiency", "description": "Output achieves the goal without excessive token use. Penalize verbose padding, repeated context, or redundant reasoning. Score 5 = lean and efficient; 1 = wasteful with no quality benefit.", "weight": 0.10},
        {"name": "turn_efficiency",  "description": "Agent reaches the answer in few turns / tool calls. Penalize unnecessary intermediate steps when fewer would suffice. Score 5 = direct path; 1 = circuitous.", "weight": 0.10},
    ]
}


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
        rubric=DEFAULT_FALLBACK_RUBRIC,
        calibration_seed_intermediates=[],
        warnings=[
            "spec inference fell back to a templated default — LLM call failed, "
            "input was empty, or response was invalid JSON",
        ],
    )


def _extract_json_value(raw: str) -> Any:
    fence_match = _CODE_FENCE_RE.search(raw)
    text = fence_match.group(1) if fence_match else raw
    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text, idx)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise ValueError("no JSON object found in response")


def _normalize_levels(raw_levels: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_levels, list):
        raise ValueError("criterion.levels must be a list")
    levels: list[dict[str, Any]] = []
    for level in raw_levels:
        if not isinstance(level, dict):
            continue
        try:
            score = int(level.get("score"))
        except (TypeError, ValueError) as e:
            raise ValueError("criterion level score must be an integer") from e
        if score < 1 or score > 5:
            raise ValueError("criterion level score must be between 1 and 5")
        label = _clean_text(level.get("label"))
        example = _clean_text(level.get("example"))
        if not label or not example:
            raise ValueError("criterion level label/example missing")
        levels.append({"score": score, "label": label, "example": example})
    levels.sort(key=lambda item: item["score"])
    if [level["score"] for level in levels] != [1, 2, 3, 4, 5]:
        raise ValueError("criterion levels must contain scores 1..5 exactly once")
    return levels


def _normalize_rubric_v2(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("rubric payload must be an object")
    task_family = _clean_text(data.get("task_family")) or "general"
    family_rationale = _clean_text(data.get("family_rationale"))
    rubric_obj = data.get("rubric")
    if not isinstance(rubric_obj, dict):
        raise ValueError("missing rubric object")
    raw_criteria = rubric_obj.get("criteria")
    if not isinstance(raw_criteria, list):
        raise ValueError("rubric.criteria must be a list")

    criteria: list[dict[str, Any]] = []
    for raw in raw_criteria:
        if not isinstance(raw, dict):
            continue
        name = _clean_text(raw.get("name"))
        description = _clean_text(raw.get("description"))
        rationale = _clean_text(raw.get("rationale"))
        try:
            weight = float(raw.get("weight", 0))
        except (TypeError, ValueError):
            weight = 0.0
        if not name or not description or weight <= 0:
            continue
        criteria.append(
            {
                "name": name,
                "description": description,
                "weight": weight,
                "rationale": rationale,
                "levels": _normalize_levels(raw.get("levels")),
            }
        )
    if len(criteria) != 5:
        raise ValueError("rubric.criteria must contain exactly 5 valid criteria")

    normalized = _normalize_weights_exact(criteria)
    return {
        "task_family": task_family,
        "family_rationale": family_rationale,
        "rubric": {"criteria": normalized},
    }


def _normalize_calibration_rows(data: Any, criteria_names: list[str]) -> list[dict[str, Any]]:
    if not isinstance(data, dict):
        raise ValueError("calibration payload must be an object")
    raw_rows = data.get("rows", data.get("calibration"))
    if not isinstance(raw_rows, list):
        raise ValueError("calibration rows missing")

    rows: list[dict[str, Any]] = []
    for raw in raw_rows:
        if not isinstance(raw, dict):
            continue
        input_text = _clean_text(raw.get("input"))
        output_text = _clean_text(raw.get("output"))
        raw_scores = raw.get("scores")
        if not input_text or not output_text or not isinstance(raw_scores, dict):
            continue
        scores: dict[str, int] = {}
        valid = True
        for name in criteria_names:
            try:
                score = int(raw_scores[name])
            except (KeyError, TypeError, ValueError):
                valid = False
                break
            if score < 1 or score > 5:
                valid = False
                break
            scores[name] = score
        if valid:
            rows.append({"input": input_text, "output": output_text, "scores": scores})

    if len(rows) < 3:
        raise ValueError("calibration must contain at least 3 valid rows")
    return rows[:3]


async def _complete_json_with_retry(
    *,
    client: Any,
    model: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    parser,
    system: str | None = None,
) -> Any:
    retry_messages = messages
    last_error: Exception | None = None
    for attempt in range(2):
        raw = await client.complete(
            model,
            retry_messages,
            max_tokens=max_tokens,
            temperature=temperature if attempt == 0 else 0.0,
            system=system,
        )
        try:
            return parser(raw)
        except ValueError as e:
            last_error = e
            retry_messages = [
                *messages,
                {
                    "role": "user",
                    "content": "Your previous reply was not valid for the requested JSON schema. "
                    "Return strict JSON only.",
                },
            ]
    assert last_error is not None
    raise last_error


def _synthesize_task_description(req: Any) -> str:
    source = _clean_text(_request_value(req, "source"))
    description = _clean_text(_request_value(req, "description"))
    values_text = _clean_text(_request_value(req, "values_text"))

    if source == "describe":
        return _join_nonempty([description, values_text])

    if source == "task_list":
        tasks = _request_value(req, "tasks") or []
        rendered: list[str] = []
        for task in tasks:
            title = _clean_text(_task_value(task, "title"))
            task_type = _clean_text(_task_value(task, "task_type"))
            task_input = _clean_text(_task_value(task, "input"))
            parts = [part for part in [title, task_type, task_input] if part]
            if parts:
                rendered.append(" | ".join(parts))
        if not rendered:
            raise ValueError("no tasks to infer from")
        bullets = "\n".join(f"- {item}" for item in rendered[:8])
        return _join_nonempty(
            [
                "This task list evaluates an agent across the following representative tasks:",
                bullets,
                values_text,
            ]
        )

    if source == "codebase":
        repo_url = _clean_text(_request_value(req, "repo_url"))
        repo_path = _clean_text(_request_value(req, "repo_path"))
        codebase_hint = _build_codebase_task_signal(repo_path or None, repo_url or None)
        return _join_nonempty([description, values_text, codebase_hint])

    return _join_nonempty([description, values_text])


async def infer_rubric_v2(
    req: Any,
    *,
    client: Any = None,
    model: str = RUBRIC_JUDGE_MODEL,
) -> dict[str, Any]:
    if client is None:
        client = LLMClient()

    task_description = _synthesize_task_description(req)
    rubric_messages = [
        {"role": "user", "content": _RUBRIC_V2_PROMPT.format(task_description=task_description)},
    ]
    rubric_payload = await _complete_json_with_retry(
        client=client,
        model=model,
        messages=rubric_messages,
        max_tokens=2500,
        temperature=0.2,
        system=_RUBRIC_V2_SYSTEM,
        parser=lambda raw: _normalize_rubric_v2(_extract_json_value(raw)),
    )

    criteria_names = [criterion["name"] for criterion in rubric_payload["rubric"]["criteria"]]
    calibration_messages = [
        {
            "role": "user",
            "content": _CALIBRATION_V2_PROMPT.format(
                task_family=rubric_payload["task_family"],
                task_description=task_description,
                rubric_json=json.dumps(rubric_payload["rubric"]),
            ),
        },
    ]
    calibration_rows = await _complete_json_with_retry(
        client=client,
        model=model,
        messages=calibration_messages,
        max_tokens=1800,
        temperature=0.2,
        system=_RUBRIC_V2_SYSTEM,
        parser=lambda raw: _normalize_calibration_rows(_extract_json_value(raw), criteria_names),
    )

    return {
        "task_family": rubric_payload["task_family"],
        "rubric": rubric_payload["rubric"],
        "calibration": calibration_rows,
        "provenance": {
            "synthesised_task_description": task_description,
            "family_rationale": rubric_payload["family_rationale"],
        },
        "warnings": [],
    }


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
