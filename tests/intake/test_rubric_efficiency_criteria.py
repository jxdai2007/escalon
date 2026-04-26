"""Default rubric includes token_efficiency + turn_efficiency criteria (Victor)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from escalon.intake.spec_inference import infer_rubric_v2


@pytest.mark.asyncio
async def test_inferred_rubric_includes_efficiency_criteria():
    """LLM-inferred rubric should always have token_efficiency + turn_efficiency."""

    # _complete_json_with_retry is called twice: once for rubric, once for calibration.
    # Return pre-normalized dicts that match each parser's expected output.
    rubric_payload = {
        "task_family": "creative_writing",
        "family_rationale": "Humor bot for animal jokes.",
        "rubric": {
            "criteria": [
                {"name": "humor",            "description": "joke quality",    "weight": 0.30, "rationale": "core", "levels": [
                    {"score": 1, "label": "poor",      "example": "not funny"},
                    {"score": 2, "label": "weak",      "example": "mildly amusing"},
                    {"score": 3, "label": "ok",        "example": "gets a smile"},
                    {"score": 4, "label": "good",      "example": "laughable"},
                    {"score": 5, "label": "excellent", "example": "hilarious"},
                ]},
                {"name": "originality",      "description": "novelty",         "weight": 0.30, "rationale": "freshness", "levels": [
                    {"score": 1, "label": "stock",     "example": "heard it"},
                    {"score": 2, "label": "tired",     "example": "familiar"},
                    {"score": 3, "label": "decent",    "example": "slightly fresh"},
                    {"score": 4, "label": "novel",     "example": "new angle"},
                    {"score": 5, "label": "unique",    "example": "never seen"},
                ]},
                {"name": "brevity",          "description": "concise",         "weight": 0.20, "rationale": "tightness", "levels": [
                    {"score": 1, "label": "verbose",   "example": "way too long"},
                    {"score": 2, "label": "long",      "example": "could cut half"},
                    {"score": 3, "label": "ok",        "example": "acceptable length"},
                    {"score": 4, "label": "tight",     "example": "lean"},
                    {"score": 5, "label": "perfect",   "example": "not a word wasted"},
                ]},
                {"name": "token_efficiency", "description": "no waste",        "weight": 0.10, "rationale": "cost", "levels": [
                    {"score": 1, "label": "wasteful",  "example": "pads heavily"},
                    {"score": 2, "label": "excess",    "example": "some padding"},
                    {"score": 3, "label": "average",   "example": "normal length"},
                    {"score": 4, "label": "lean",      "example": "tight output"},
                    {"score": 5, "label": "minimal",   "example": "only what needed"},
                ]},
                {"name": "turn_efficiency",  "description": "direct path",     "weight": 0.10, "rationale": "turns", "levels": [
                    {"score": 1, "label": "circuitous","example": "10 steps for 1"},
                    {"score": 2, "label": "roundabout","example": "several redundant"},
                    {"score": 3, "label": "average",   "example": "typical path"},
                    {"score": 4, "label": "direct",    "example": "few turns"},
                    {"score": 5, "label": "optimal",   "example": "single turn"},
                ]},
            ],
        },
    }

    calibration_payload = [
        {
            "input": "Tell me an animal joke",
            "output": "Why did the cat sit on the computer? To keep an eye on the mouse.",
            "scores": {
                "humor": 4, "originality": 3, "brevity": 5,
                "token_efficiency": 5, "turn_efficiency": 5,
            },
        },
        {
            "input": "Funny dog fact",
            "output": "Dogs have wet noses to absorb scent chemicals — that's why they're always sniffing everything.",
            "scores": {
                "humor": 3, "originality": 4, "brevity": 4,
                "token_efficiency": 4, "turn_efficiency": 5,
            },
        },
        {
            "input": "Penguin one-liner",
            "output": "Why don't penguins fly? Because they can't afford plane tickets.",
            "scores": {
                "humor": 5, "originality": 4, "brevity": 5,
                "token_efficiency": 5, "turn_efficiency": 5,
            },
        },
    ]

    side_effects = [rubric_payload, calibration_payload]

    with patch(
        "escalon.intake.spec_inference._complete_json_with_retry",
        new_callable=AsyncMock,
        side_effect=side_effects,
    ):
        result = await infer_rubric_v2({
            "source": "describe",
            "description": "humor bot for animal jokes",
        })

    names = {c["name"] for c in result["rubric"]["criteria"]}
    assert "token_efficiency" in names, f"token_efficiency missing from {names}"
    assert "turn_efficiency" in names, f"turn_efficiency missing from {names}"


def test_default_fallback_rubric_includes_efficiency():
    """Hardcoded fallback rubric has both efficiency criteria."""
    from escalon.intake.spec_inference import DEFAULT_FALLBACK_RUBRIC

    names = {c["name"] for c in DEFAULT_FALLBACK_RUBRIC["criteria"]}
    assert "token_efficiency" in names, "fallback rubric missing token_efficiency"
    assert "turn_efficiency" in names, "fallback rubric missing turn_efficiency"
