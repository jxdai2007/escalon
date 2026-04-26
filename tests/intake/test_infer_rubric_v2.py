from __future__ import annotations

from pathlib import Path

import pytest

from escalon.intake.spec_inference import (
    _extract_json_value,
    _synthesize_task_description,
    infer_rubric_v2,
)


RUBRIC_PAYLOAD = """
{
  "task_family": "api-chaining",
  "family_rationale": "The request emphasizes multi-step API usage and reliable orchestration.",
  "rubric": {
    "criteria": [
      {"name": "api_selection_accuracy", "description": "Chooses the right APIs.", "weight": 3, "rationale": "Core task fit.", "levels": [{"score": 1, "label": "api_selection_accuracy_1", "example": "api_selection_accuracy example 1"}, {"score": 2, "label": "api_selection_accuracy_2", "example": "api_selection_accuracy example 2"}, {"score": 3, "label": "api_selection_accuracy_3", "example": "api_selection_accuracy example 3"}, {"score": 4, "label": "api_selection_accuracy_4", "example": "api_selection_accuracy example 4"}, {"score": 5, "label": "api_selection_accuracy_5", "example": "api_selection_accuracy example 5"}]},
      {"name": "parameter_correctness", "description": "Uses parameters correctly.", "weight": 2, "rationale": "Bad params break flows.", "levels": [{"score": 1, "label": "parameter_correctness_1", "example": "parameter_correctness example 1"}, {"score": 2, "label": "parameter_correctness_2", "example": "parameter_correctness example 2"}, {"score": 3, "label": "parameter_correctness_3", "example": "parameter_correctness example 3"}, {"score": 4, "label": "parameter_correctness_4", "example": "parameter_correctness example 4"}, {"score": 5, "label": "parameter_correctness_5", "example": "parameter_correctness example 5"}]},
      {"name": "error_recovery", "description": "Recovers from failures.", "weight": 2, "rationale": "Flows need resilience.", "levels": [{"score": 1, "label": "error_recovery_1", "example": "error_recovery example 1"}, {"score": 2, "label": "error_recovery_2", "example": "error_recovery example 2"}, {"score": 3, "label": "error_recovery_3", "example": "error_recovery example 3"}, {"score": 4, "label": "error_recovery_4", "example": "error_recovery example 4"}, {"score": 5, "label": "error_recovery_5", "example": "error_recovery example 5"}]},
      {"name": "state_tracking", "description": "Maintains state coherently.", "weight": 1, "rationale": "Multi-step work depends on context.", "levels": [{"score": 1, "label": "state_tracking_1", "example": "state_tracking example 1"}, {"score": 2, "label": "state_tracking_2", "example": "state_tracking example 2"}, {"score": 3, "label": "state_tracking_3", "example": "state_tracking example 3"}, {"score": 4, "label": "state_tracking_4", "example": "state_tracking example 4"}, {"score": 5, "label": "state_tracking_5", "example": "state_tracking example 5"}]},
      {"name": "output_clarity", "description": "Keeps outputs clear.", "weight": 2, "rationale": "Readable outputs matter for operators.", "levels": [{"score": 1, "label": "output_clarity_1", "example": "output_clarity example 1"}, {"score": 2, "label": "output_clarity_2", "example": "output_clarity example 2"}, {"score": 3, "label": "output_clarity_3", "example": "output_clarity example 3"}, {"score": 4, "label": "output_clarity_4", "example": "output_clarity example 4"}, {"score": 5, "label": "output_clarity_5", "example": "output_clarity example 5"}]}
    ]
  },
  "provenance": {
    "notes": "derived from description and values"
  }
}
"""

CALIBRATION_PAYLOAD = """
{
  "rows": [
    {"input": "Task input 1", "output": "Task output 1", "scores": {"api_selection_accuracy": 4, "parameter_correctness": 4, "error_recovery": 3, "state_tracking": 4, "output_clarity": 5}},
    {"input": "Task input 2", "output": "Task output 2", "scores": {"api_selection_accuracy": 3, "parameter_correctness": 5, "error_recovery": 4, "state_tracking": 3, "output_clarity": 4}},
    {"input": "Task input 3", "output": "Task output 3", "scores": {"api_selection_accuracy": 5, "parameter_correctness": 4, "error_recovery": 4, "state_tracking": 5, "output_clarity": 4}}
  ]
}
"""


@pytest.mark.asyncio
async def test_infer_rubric_v2_describe_returns_prefilled_rubric_and_calibration():
    class StubClient:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        async def complete(self, model, messages, **kwargs):  # noqa: ANN001
            self.calls.append({"model": model, "messages": messages, "kwargs": kwargs})
            return [RUBRIC_PAYLOAD, CALIBRATION_PAYLOAD][len(self.calls) - 1]

    client = StubClient()

    result = await infer_rubric_v2(
        {
            "source": "describe",
            "description": "  Build an agent that chains APIs to complete onboarding workflows.  ",
            "values_text": "  Reliability over flash. Clear operator handoffs.  ",
        },
        client=client,
    )

    assert result["task_family"] == "api-chaining"
    assert len(result["rubric"]["criteria"]) == 5
    assert all(len(criterion["levels"]) == 5 for criterion in result["rubric"]["criteria"])
    assert sum(criterion["weight"] for criterion in result["rubric"]["criteria"]) == pytest.approx(1.0)
    assert len(result["calibration"]) == 3
    assert result["provenance"]["synthesised_task_description"] == (
        "Build an agent that chains APIs to complete onboarding workflows.\n\n"
        "Reliability over flash. Clear operator handoffs."
    )
    assert result["warnings"] == []
    assert len(client.calls) == 2


@pytest.mark.asyncio
async def test_infer_rubric_v2_normalizes_weights_to_exactly_one():
    rubric_payload = """
    {
      "task_family": "api-chaining",
      "family_rationale": "The request emphasizes multi-step API usage and reliable orchestration.",
      "rubric": {
        "criteria": [
          {"name": "criterion_one", "description": "One.", "weight": 1, "rationale": "r1", "levels": [{"score": 1, "label": "c1_1", "example": "e"}, {"score": 2, "label": "c1_2", "example": "e"}, {"score": 3, "label": "c1_3", "example": "e"}, {"score": 4, "label": "c1_4", "example": "e"}, {"score": 5, "label": "c1_5", "example": "e"}]},
          {"name": "criterion_two", "description": "Two.", "weight": 1, "rationale": "r2", "levels": [{"score": 1, "label": "c2_1", "example": "e"}, {"score": 2, "label": "c2_2", "example": "e"}, {"score": 3, "label": "c2_3", "example": "e"}, {"score": 4, "label": "c2_4", "example": "e"}, {"score": 5, "label": "c2_5", "example": "e"}]},
          {"name": "criterion_three", "description": "Three.", "weight": 1, "rationale": "r3", "levels": [{"score": 1, "label": "c3_1", "example": "e"}, {"score": 2, "label": "c3_2", "example": "e"}, {"score": 3, "label": "c3_3", "example": "e"}, {"score": 4, "label": "c3_4", "example": "e"}, {"score": 5, "label": "c3_5", "example": "e"}]},
          {"name": "criterion_four", "description": "Four.", "weight": 1, "rationale": "r4", "levels": [{"score": 1, "label": "c4_1", "example": "e"}, {"score": 2, "label": "c4_2", "example": "e"}, {"score": 3, "label": "c4_3", "example": "e"}, {"score": 4, "label": "c4_4", "example": "e"}, {"score": 5, "label": "c4_5", "example": "e"}]},
          {"name": "criterion_five", "description": "Five.", "weight": 2, "rationale": "r5", "levels": [{"score": 1, "label": "c5_1", "example": "e"}, {"score": 2, "label": "c5_2", "example": "e"}, {"score": 3, "label": "c5_3", "example": "e"}, {"score": 4, "label": "c5_4", "example": "e"}, {"score": 5, "label": "c5_5", "example": "e"}]}
        ]
      }
    }
    """
    calibration_payload = """
    {
      "rows": [
        {"input": "Task input 1", "output": "Task output 1", "scores": {"criterion_one": 4, "criterion_two": 4, "criterion_three": 3, "criterion_four": 4, "criterion_five": 5}},
        {"input": "Task input 2", "output": "Task output 2", "scores": {"criterion_one": 3, "criterion_two": 5, "criterion_three": 4, "criterion_four": 3, "criterion_five": 4}},
        {"input": "Task input 3", "output": "Task output 3", "scores": {"criterion_one": 5, "criterion_two": 4, "criterion_three": 4, "criterion_four": 5, "criterion_five": 4}}
      ]
    }
    """

    class StubClient:
        def __init__(self) -> None:
            self.calls = 0

        async def complete(self, model, messages, **kwargs):  # noqa: ANN001
            self.calls += 1
            return rubric_payload if self.calls == 1 else calibration_payload

    result = await infer_rubric_v2(
        {"source": "describe", "description": "Build an agent.", "values_text": "Be precise."},
        client=StubClient(),
    )

    assert sum(criterion["weight"] for criterion in result["rubric"]["criteria"]) == 1.0


def test_synthesize_task_description_codebase_uses_repo_signal(tmp_path: Path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    big_file = src_dir / "service.py"
    big_file.write_text("def fn():\n" + ("    return 1\n" * 600))

    description = _synthesize_task_description(
        {
            "source": "codebase",
            "description": "Help with this backend.",
            "values_text": "Prioritize maintainability.",
            "repo_path": str(tmp_path),
        }
    )

    assert "Help with this backend." in description
    assert "Prioritize maintainability." in description
    assert "src/service.py" in description
    assert "refactors, bug fixes, test writing, documentation, feature additions, and code explanations" in description


def test_synthesize_task_description_codebase_prefers_repo_url_when_both_present(tmp_path: Path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    big_file = src_dir / "service.py"
    big_file.write_text("def fn():\n" + ("    return 1\n" * 600))

    description = _synthesize_task_description(
        {
            "source": "codebase",
            "description": "Help with this backend.",
            "values_text": "Prioritize maintainability.",
            "repo_path": str(tmp_path),
            "repo_url": "https://github.com/example/project",
        }
    )

    assert "https://github.com/example/project" in description
    assert str(tmp_path) not in description


def test_extract_json_value_handles_fenced_json_with_chatter():
    raw = 'Preface\n```json\n{"task_family":"general","rubric":{"criteria":[]}}\n```\nthanks'
    parsed = _extract_json_value(raw)
    assert parsed["task_family"] == "general"


@pytest.mark.asyncio
async def test_infer_rubric_v2_retries_once_after_invalid_rubric_response():
    class StubClient:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        async def complete(self, model, messages, **kwargs):  # noqa: ANN001
            self.calls.append({"model": model, "messages": messages, "kwargs": kwargs})
            if len(self.calls) == 1:
                return "not json"
            if len(self.calls) == 2:
                return RUBRIC_PAYLOAD
            return CALIBRATION_PAYLOAD

    client = StubClient()
    result = await infer_rubric_v2(
        {"source": "describe", "description": "Build an agent.", "values_text": "Be precise."},
        client=client,
    )

    assert result["task_family"] == "api-chaining"
    assert len(client.calls) == 3
    retry_call = client.calls[1]
    retry_messages = retry_call["messages"]
    assert retry_call["kwargs"]["temperature"] == 0.0
    assert retry_messages[-1]["role"] == "user"
    assert "previous reply was not valid" in retry_messages[-1]["content"]


@pytest.mark.asyncio
async def test_infer_rubric_v2_retries_once_after_invalid_calibration_response():
    class StubClient:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        async def complete(self, model, messages, **kwargs):  # noqa: ANN001
            self.calls.append({"model": model, "messages": messages, "kwargs": kwargs})
            if len(self.calls) == 1:
                return RUBRIC_PAYLOAD
            if len(self.calls) == 2:
                return "still not json"
            return CALIBRATION_PAYLOAD

    client = StubClient()
    result = await infer_rubric_v2(
        {"source": "describe", "description": "Build an agent.", "values_text": "Be precise."},
        client=client,
    )

    assert len(result["calibration"]) == 3
    assert len(client.calls) == 3
    retry_call = client.calls[2]
    retry_messages = retry_call["messages"]
    assert retry_call["kwargs"]["temperature"] == 0.0
    assert retry_messages[-1]["role"] == "user"
    assert "previous reply was not valid" in retry_messages[-1]["content"]


@pytest.mark.asyncio
async def test_infer_rubric_v2_raises_after_two_invalid_rubric_responses():
    class StubClient:
        async def complete(self, model, messages, **kwargs):  # noqa: ANN001
            return "definitely not json"

    with pytest.raises(ValueError, match="no JSON object found|invalid JSON"):
        await infer_rubric_v2(
            {"source": "describe", "description": "Build an agent.", "values_text": "Be precise."},
            client=StubClient(),
        )


@pytest.mark.asyncio
async def test_infer_rubric_v2_task_list_empty_tasks_raise_value_error():
    with pytest.raises(ValueError, match="no tasks to infer from"):
        await infer_rubric_v2({"source": "task_list", "tasks": []})
