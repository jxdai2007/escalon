"""Tests for escalon.introspect.rules.validate_pick + infer_task_properties."""

from __future__ import annotations

from escalon.introspect.rules import FORBIDDEN, infer_task_properties, validate_pick


def test_validate_pick_allows_prompt_rewrite_everywhere() -> None:
    for tags in [set(), {"math_reasoning"}, {"no_verifiable_signal"}, {"multi_hop_reasoning"}]:
        ok, _ = validate_pick("prompt-rewrite", tags)
        assert ok


def test_validate_pick_allows_critic_insert_everywhere() -> None:
    for tags in [set(), {"math_reasoning"}, {"single_block_agent"}]:
        ok, _ = validate_pick("critic-insert", tags)
        assert ok


def test_validate_pick_blocks_self_refine_on_math() -> None:
    ok, reason = validate_pick("self-refine", {"math_reasoning"})
    assert not ok
    assert "2303.17651" in reason


def test_validate_pick_blocks_self_refine_on_verification() -> None:
    ok, _ = validate_pick("self-refine", {"pure_verification"})
    assert not ok


def test_validate_pick_blocks_context_compress_on_multi_hop() -> None:
    ok, reason = validate_pick("context-compress", {"multi_hop_reasoning"})
    assert not ok
    assert "2310.04408" in reason


def test_validate_pick_blocks_self_consistency_without_signal() -> None:
    ok, _ = validate_pick("self-consistency", {"no_verifiable_signal"})
    assert not ok


def test_validate_pick_blocks_debate_on_solo() -> None:
    ok, _ = validate_pick("debate", {"single_block_agent"})
    assert not ok


def test_validate_pick_passes_self_refine_on_humor() -> None:
    # Humor agent has no forbidden property against self-refine
    ok, _ = validate_pick("self-refine", {"no_verifiable_signal", "single_block_agent"})
    assert ok


def test_forbidden_rules_cite_papers() -> None:
    # Every FORBIDDEN entry must cite a paper or give an explicit reason.
    for (strategy, tag), reason in FORBIDDEN.items():
        assert reason, f"({strategy}, {tag}) missing reason"
        assert len(reason) > 10


# --- infer_task_properties ---


def test_infer_humor_agent() -> None:
    props = infer_task_properties(
        task_description="write a funny caption",
        archetype="solo",
        num_blocks=1,
        has_ground_truth=False,
        has_multi_hop=False,
    )
    assert "single_block_agent" in props
    assert "no_verifiable_signal" in props
    # humor has no math / multi-hop / verification tag
    assert "math_reasoning" not in props
    assert "multi_hop_reasoning" not in props


def test_infer_coder_agent() -> None:
    props = infer_task_properties(
        task_description="Solve each HumanEval problem",
        archetype="multi-agent",
        num_blocks=3,
        has_ground_truth=True,
        has_multi_hop=False,
    )
    assert "math_reasoning" in props          # "humaneval" keyword
    assert "pure_verification" in props
    assert "single_block_agent" not in props


def test_infer_rag_agent() -> None:
    props = infer_task_properties(
        task_description="Answer multi-hop questions",
        archetype="tool-heavy",
        num_blocks=1,
        has_ground_truth=True,
        has_multi_hop=True,
    )
    assert "multi_hop_reasoning" in props
    assert "single_block_agent" in props


def test_infer_math_keyword_detection() -> None:
    for kw in ("calculate", "prove", "solve", "equation", "compute"):
        props = infer_task_properties(
            task_description=f"please {kw} the thing",
            archetype="solo",
            num_blocks=1,
            has_ground_truth=False,
            has_multi_hop=False,
        )
        assert "math_reasoning" in props, f"missed keyword: {kw}"
