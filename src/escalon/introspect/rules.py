"""Hardcoded rules that override the meta-selector's strategy picks.

Each rule cites a paper showing why the combination is forbidden. The meta-selector
LLM proposes strategies; validate_pick() vetoes any that violate a rule before
execution.

See docs/DESIGN.md Appendix F for the full rationale.
"""

from __future__ import annotations

# (strategy, task_property) -> paper citation explaining why forbidden
FORBIDDEN: dict[tuple[str, str], str] = {
    ("self-refine", "math_reasoning"): (
        "Madaan et al. 2023 (arXiv 2303.17651): 0% improvement on math tasks; "
        "94% of ChatGPT feedback was 'everything looks good' (false positive)"
    ),
    ("self-refine", "pure_verification"): (
        "Same paper: self-refine depends on the feedback LLM detecting errors "
        "it couldn't detect on first generation; fails on verifiable-correctness tasks"
    ),
    ("context-compress", "multi_hop_reasoning"): (
        "Xu et al. 2023 RECOMP (arXiv 2310.04408): abstractive compression on "
        "HotpotQA drops faithfulness from 80-97% to 67%; multi-doc synthesis "
        "across hops is unreliable"
    ),
    ("self-consistency", "no_verifiable_signal"): (
        "Wang et al. 2022 (arXiv 2203.11171): self-consistency aggregates via "
        "majority vote or LLM-aggregation; needs verifiable-ish signal, else "
        "aggregating N bad samples gives a bad sample"
    ),
    ("debate", "single_block_agent"): (
        "Du et al. 2023 (arXiv 2305.14325): debate requires multiple agents to "
        "argue; degenerate on solo-LLM architectures"
    ),
    ("topology-trim", "single_block_agent"): (
        "Nothing to trim"
    ),
}

# Strategies that have no known contraindications for our 3 reference agents.
ALWAYS_OK: frozenset[str] = frozenset({"prompt-rewrite", "critic-insert"})


def validate_pick(strategy: str, task_properties: set[str]) -> tuple[bool, str]:
    """Return (allowed, reason). False blocks the meta-selector from picking this strategy.

    A strategy is allowed unless (strategy, tag) appears in FORBIDDEN for any tag
    in task_properties.

    Args:
        strategy: strategy name (e.g. "self-refine")
        task_properties: set of tags describing the task (e.g. {"math_reasoning", "pure_verification"})

    Returns:
        (True, "ok") if allowed; (False, citation) if forbidden.
    """
    for (forbidden_strategy, property_tag), reason in FORBIDDEN.items():
        if strategy == forbidden_strategy and property_tag in task_properties:
            return False, reason
    return True, "ok"


def infer_task_properties(
    *,
    task_description: str,
    archetype: str,
    num_blocks: int,
    has_ground_truth: bool,
    has_multi_hop: bool,
) -> set[str]:
    """Infer the set of task-property tags from introspector output + task text.

    Used to gate strategy picks. Tags match the property_tag side of FORBIDDEN.
    """
    props: set[str] = set()
    text = task_description.lower()

    math_keywords = ("calculate", "prove", "solve", "equation", "compute", "math")
    if any(k in text for k in math_keywords) or "humaneval" in text:
        props.add("math_reasoning")

    if has_ground_truth or archetype == "multi-agent" and "code" in text:
        props.add("pure_verification")

    if has_multi_hop or "multi-hop" in text or "multiple documents" in text:
        props.add("multi_hop_reasoning")

    if not has_ground_truth and archetype == "solo":
        props.add("no_verifiable_signal")

    if num_blocks == 1:
        props.add("single_block_agent")

    return props
