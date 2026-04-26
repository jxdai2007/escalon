"""Tests for the meta-selector (DESIGN §5.6 + Appendix A).

Covers:
 (a) Valid 3-pick LLM response returned as-is.
 (b) LLM picks a FORBIDDEN strategy → vetoed from results.
 (c) Malformed JSON → fallback picks returned (non-empty).
 (d) All picks vetoed → retry, then fallback if still empty.
 (e) LLM picks unknown strategy name → filtered out.
 (f) self-consistency NOT vetoed when task_properties lacks no_verifiable_signal.
     Note: humor's full props include no_verifiable_signal which DOES veto self-consistency —
     we test a subset without that tag to prove validate_pick is not over-broad.
 (g) Most-blamed block from diagnosis is used as target in fallback picks.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from escalon.api.models import (
    ArchProfile,
    BlockBlame,
    Diagnosis,
    FailureMode,
    Rubric,
    RubricCriterion,
)
from escalon.introspect.selector import select_strategies

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


def make_arch(archetype: str = "solo", num_blocks: int = 1) -> ArchProfile:
    return ArchProfile(archetype=archetype, num_blocks=num_blocks)  # type: ignore[arg-type]


def make_diagnosis(block_blame: list[tuple[str, float]] | None = None) -> Diagnosis:
    return Diagnosis(
        failure_modes=[
            FailureMode(component="planner", symptom="verbose output", severity="medium")
        ],
        block_blame=[BlockBlame(block_id=bid, rank_share=share) for bid, share in (block_blame or [])],
        root_cause="planner over-generates",
    )


def make_rubric() -> Rubric:
    return Rubric(
        criteria=[RubricCriterion(name="correctness", description="pass unit tests", weight=1.0)]
    )


def canned_response(picks: list[dict], reasoning: str = "test reasoning") -> str:
    return json.dumps({"picks": picks, "selector_reasoning": reasoning})


# ---------------------------------------------------------------------------
# (a) Valid 3-pick LLM response → returned as-is
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_valid_three_picks_returned():
    three_picks = [
        {"strategy": "prompt-rewrite", "target": "planner", "expected_gain": 0.12, "rationale": "r1"},
        {"strategy": "critic-insert", "target": "coder", "expected_gain": 0.08, "rationale": "r2"},
        {"strategy": "self-refine", "target": "whole_agent", "expected_gain": 0.05, "rationale": "r3"},
    ]
    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(return_value=canned_response(three_picks))

    result = await select_strategies(
        make_arch("multi-agent", num_blocks=3),
        make_diagnosis(),
        make_rubric(),
        task_properties=set(),
        client=mock_client,
    )

    assert len(result.picks) == 3
    strategies = [p.strategy for p in result.picks]
    assert "prompt-rewrite" in strategies
    assert "critic-insert" in strategies
    assert "self-refine" in strategies
    assert result.selector_reasoning == "test reasoning"
    # Only one LLM call needed (no vetoes)
    assert mock_client.complete.call_count == 1


# ---------------------------------------------------------------------------
# (b) LLM picks FORBIDDEN strategy → vetoed from returned picks
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_forbidden_strategy_vetoed():
    # self-refine is forbidden for math_reasoning
    picks_with_forbidden = [
        {"strategy": "self-refine", "target": "whole_agent", "expected_gain": 0.10, "rationale": "iter"},
        {"strategy": "prompt-rewrite", "target": "planner", "expected_gain": 0.08, "rationale": "rewrite"},
    ]
    # Retry response replaces with valid picks
    retry_picks = [
        {"strategy": "critic-insert", "target": "whole_agent", "expected_gain": 0.09, "rationale": "critic"},
        {"strategy": "prompt-rewrite", "target": "planner", "expected_gain": 0.08, "rationale": "rewrite"},
    ]

    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(
        side_effect=[
            canned_response(picks_with_forbidden),
            canned_response(retry_picks, reasoning="retry reasoning"),
        ]
    )

    result = await select_strategies(
        make_arch("solo", num_blocks=1),
        make_diagnosis(),
        make_rubric(),
        task_properties={"math_reasoning"},
        client=mock_client,
    )

    strategy_names = [p.strategy for p in result.picks]
    assert "self-refine" not in strategy_names
    assert "prompt-rewrite" in strategy_names or "critic-insert" in strategy_names
    # Two calls: initial + retry
    assert mock_client.complete.call_count == 2


# ---------------------------------------------------------------------------
# (c) LLM returns malformed JSON → fallback picks (non-empty)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_malformed_json_triggers_fallback():
    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(return_value="Sorry, I cannot help with that.")

    result = await select_strategies(
        make_arch("solo", num_blocks=1),
        make_diagnosis(),
        make_rubric(),
        task_properties=set(),  # no forbidden props so fallback passes validation
        client=mock_client,
    )

    # Fallback must return non-empty picks
    assert len(result.picks) > 0
    # All returned strategies must be real registered names
    from escalon.strategies import all_names
    registered = set(all_names())
    for pick in result.picks:
        assert pick.strategy in registered
    # Only one LLM call (no retry on parse failure)
    assert mock_client.complete.call_count == 1


# ---------------------------------------------------------------------------
# (d) All picks vetoed → retry, then fallback if still empty
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_all_vetoed_then_fallback():
    # self-refine + context-compress both forbidden for multi_hop + math
    all_forbidden = [
        {"strategy": "self-refine", "target": "whole_agent", "expected_gain": 0.1, "rationale": "r"},
        {"strategy": "context-compress", "target": "retrieval", "expected_gain": 0.1, "rationale": "r"},
    ]
    # Retry also returns forbidden picks → still empty after validation
    retry_all_forbidden = [
        {"strategy": "self-refine", "target": "whole_agent", "expected_gain": 0.1, "rationale": "r"},
    ]

    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(
        side_effect=[
            canned_response(all_forbidden),
            canned_response(retry_all_forbidden, reasoning="retry failed too"),
        ]
    )

    result = await select_strategies(
        make_arch("rag-heavy", num_blocks=2),
        make_diagnosis(),
        make_rubric(),
        task_properties={"math_reasoning", "multi_hop_reasoning"},
        client=mock_client,
    )

    # Must fall back — fallback for rag-heavy is ["context-compress", "critic-insert", "self-refine"]
    # but context-compress and self-refine are forbidden → only critic-insert survives
    assert len(result.picks) > 0
    strategy_names = [p.strategy for p in result.picks]
    assert "self-refine" not in strategy_names
    assert "context-compress" not in strategy_names
    # critic-insert is ALWAYS_OK
    assert "critic-insert" in strategy_names or "prompt-rewrite" in strategy_names
    # Two LLM calls
    assert mock_client.complete.call_count == 2


# ---------------------------------------------------------------------------
# (e) LLM picks unknown strategy name → filtered out
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_unknown_strategy_filtered():
    picks_with_unknown = [
        {"strategy": "nonexistent-strategy", "target": "whole_agent", "expected_gain": 0.15, "rationale": "r"},
        {"strategy": "prompt-rewrite", "target": "planner", "expected_gain": 0.10, "rationale": "r2"},
    ]

    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(return_value=canned_response(picks_with_unknown))

    result = await select_strategies(
        make_arch("solo"),
        make_diagnosis(),
        make_rubric(),
        task_properties=set(),
        client=mock_client,
    )

    strategy_names = [p.strategy for p in result.picks]
    assert "nonexistent-strategy" not in strategy_names
    assert "prompt-rewrite" in strategy_names


# ---------------------------------------------------------------------------
# (f) self-consistency NOT vetoed when no_verifiable_signal is absent
#
# Note: humor's full props include no_verifiable_signal which DOES veto
# self-consistency per validate_pick. Here we test task_properties that lack
# that tag to verify validate_pick is not over-broad and does not veto
# self-consistency for unrelated properties like single_block_agent.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_self_consistency_not_vetoed_without_no_verifiable_signal():
    picks = [
        {"strategy": "self-consistency", "target": "whole_agent", "expected_gain": 0.12, "rationale": "r"},
        {"strategy": "critic-insert", "target": "whole_agent", "expected_gain": 0.08, "rationale": "r2"},
    ]

    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(return_value=canned_response(picks))

    # single_block_agent only — self-consistency is NOT forbidden for this property alone
    result = await select_strategies(
        make_arch("solo", num_blocks=1),
        make_diagnosis(),
        make_rubric(),
        task_properties={"single_block_agent"},  # no no_verifiable_signal
        client=mock_client,
    )

    strategy_names = [p.strategy for p in result.picks]
    assert "self-consistency" in strategy_names
    # Only 1 call — no vetoes triggered
    assert mock_client.complete.call_count == 1


# ---------------------------------------------------------------------------
# (g) Most-blamed block from diagnosis used as fallback target
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_most_blamed_block_used_as_fallback_target():
    # Force fallback by returning malformed JSON
    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(return_value="```oops```")

    diagnosis = make_diagnosis(block_blame=[("tester", 0.15), ("coder", 0.68), ("planner", 0.17)])

    result = await select_strategies(
        make_arch("multi-agent", num_blocks=3),
        diagnosis,
        make_rubric(),
        task_properties=set(),
        client=mock_client,
    )

    # coder has highest rank_share → should be the fallback target for at least the first pick
    assert len(result.picks) > 0
    targets = [p.target for p in result.picks]
    assert "coder" in targets


# ---------------------------------------------------------------------------
# Additional: selector_reasoning preserved from LLM on success
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_selector_reasoning_preserved():
    picks = [
        {"strategy": "prompt-rewrite", "target": "planner", "expected_gain": 0.10, "rationale": "r"},
    ]
    expected_reasoning = "Planner is verbose; rewrite is cheapest fix."

    mock_client = AsyncMock()
    mock_client.complete = AsyncMock(return_value=canned_response(picks, reasoning=expected_reasoning))

    result = await select_strategies(
        make_arch("multi-agent", num_blocks=2),
        make_diagnosis(),
        make_rubric(),
        task_properties=set(),
        client=mock_client,
    )

    assert result.selector_reasoning == expected_reasoning
