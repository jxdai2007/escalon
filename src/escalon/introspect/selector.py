"""Meta-selector: architecture-aware strategy picker.

DESIGN §5.6 + App A — meta-selector (the core contribution).

Given (arch_profile, diagnosis, rubric, task_properties), calls Claude Opus to pick
2-3 optimization strategies from the v0 catalog. Validates picks against the hardcoded
FORBIDDEN rules (rules.py), retries once on vetoes, then falls back to archetype
defaults if the result is still empty.
"""

from __future__ import annotations

import json
import logging
import re

from ..api.models import ArchProfile, Diagnosis, Rubric, SelectStrategiesResponse, StrategyPick
from ..config import META_SELECTOR_MODEL
from ..eval.client import LLMClient
from ..introspect.rules import validate_pick
from ..strategies import all_names  # triggers registration

logger = logging.getLogger(__name__)

STRATEGY_CATALOG: dict[str, dict[str, str]] = {
    "prompt-rewrite": {
        "when_it_helps": "weak prompt, consistent missed rubric criteria, bad first-draft quality",
        "granularity": "block",
        "cost": "~20 LLM calls",
        "description": "Rewrites target block's system prompt conditioned on failure examples. Iterative mode: run, score, rewrite until no gain for 2 iters.",
    },
    "critic-insert": {
        "when_it_helps": "high error rate, no self-check, hallucinations, no critique loop",
        "granularity": "block",
        "cost": "~40 LLM calls",
        "description": "Inserts a critic node downstream of target. Universal safety — always OK to pick, no contraindications.",
    },
    "self-consistency": {
        "when_it_helps": "inconsistent outputs across re-runs, task has verifiable or rankable signal",
        "granularity": "block",
        "cost": "N×baseline cost (N=3)",
        "description": "Wraps target with N=3 sampling + aggregation (majority vote or LLM-aggregator). FORBIDDEN when no_verifiable_signal.",
    },
    "self-refine": {
        "when_it_helps": "mediocre first drafts, open-ended creative tasks, improvement with iteration",
        "granularity": "block",
        "cost": "~3× baseline cost",
        "description": "Reflect→revise loop (Madaan 2303.17651), max 4 iters. HARDCODED FORBIDDEN on math_reasoning / pure_verification tasks.",
    },
    "context-compress": {
        "when_it_helps": "long-context degradation, retrieved noise, many tool calls",
        "granularity": "inter-block",
        "cost": "~20 LLM calls",
        "description": "Abstractive summarization (RECOMP-style) before target block, ~20% length. HARDCODED FORBIDDEN on multi_hop_reasoning tasks.",
    },
}

SELECTOR_SYSTEM = (
    "You are escalon, a meta-optimizer for LLM agents. "
    "Your job: given an agent description, its failure modes, its scoring rubric, and "
    "a library of optimization strategies, pick the 2-3 strategies most likely to produce "
    "the largest improvement. Return ONLY valid JSON — no markdown fences, no prose outside JSON."
)

FALLBACK: dict[str, list[str]] = {
    "solo": ["self-consistency", "critic-insert", "prompt-rewrite"],
    "multi-agent": ["prompt-rewrite", "prompt-rewrite", "context-compress"],
    "tool-heavy": ["context-compress", "critic-insert", "self-refine"],
    "rag-heavy": ["context-compress", "critic-insert", "self-refine"],
    "hybrid": ["prompt-rewrite", "critic-insert", "context-compress"],
}


def _build_catalog_text() -> str:
    """Format catalog for prompt, only including registered strategies."""
    registered = set(all_names())
    lines = []
    for i, (name, info) in enumerate(STRATEGY_CATALOG.items(), 1):
        if name not in registered:
            continue
        lines.append(
            f"{i}. {name:<20} | {info['when_it_helps']}\n"
            f"   granularity: {info['granularity']} | cost: {info['cost']}\n"
            f"   {info['description']}"
        )
    return "\n\n".join(lines)


def _build_prompt(
    arch: ArchProfile,
    diagnosis: Diagnosis,
    rubric: Rubric,
    max_picks: int,
    extra_context: str = "",
) -> str:
    arch_json = arch.model_dump_json(indent=2)
    failure_modes = "; ".join(
        f"{fm.component}:{fm.symptom}({fm.severity})" for fm in diagnosis.failure_modes
    ) or "none"
    block_blame = ", ".join(
        f"{bb.block_id}={bb.rank_share:.0%}" for bb in sorted(diagnosis.block_blame, key=lambda b: -b.rank_share)
    ) or "none"
    criteria = "\n".join(
        f"  - {c.name} (weight {c.weight}): {c.description}" for c in rubric.criteria
    )
    catalog = _build_catalog_text()
    return (
        f"AGENT PROFILE:\n{arch_json}\n\n"
        f"DIAGNOSIS:\nFailure modes: {failure_modes}\n"
        f"Block-level blame: {block_blame}\nRoot cause: {diagnosis.root_cause}\n\n"
        f"RUBRIC CRITERIA:\n{criteria}\n\n"
        f"STRATEGY LIBRARY:\n{catalog}\n\n"
        f"{extra_context}"
        f"INSTRUCTIONS: pick at most {max_picks} strategies. "
        "One per block preferred; composing is OK. Prefer cheaper strategies when gains similar. "
        "Return picks=[] if no strategy clearly matches. Check catalog FORBIDDEN notes. "
        'Return JSON only: {"picks": [{"strategy":"...","target":"...","expected_gain":0.0,"rationale":"..."}],'
        '"selector_reasoning":"..."}'
    )


def _parse_response(text: str) -> dict | None:
    """Extract the first JSON object from the response text."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group())
    except json.JSONDecodeError:
        return None


def _picks_from_parsed(parsed: dict, registered: set[str]) -> list[StrategyPick]:
    """Convert parsed dict to StrategyPick list, dropping unknown strategy names."""
    picks = []
    for raw in parsed.get("picks", []):
        try:
            strategy = raw.get("strategy", "")
            if strategy not in registered:
                logger.warning("Dropping unknown strategy %r", strategy)
                continue
            picks.append(
                StrategyPick(
                    strategy=strategy,
                    target=raw.get("target", "whole_agent"),
                    expected_gain=float(raw.get("expected_gain", 0.0)),
                    rationale=raw.get("rationale", ""),
                    expected_cost=0,
                )
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping malformed pick %r: %s", raw, exc)
    return picks


def _most_blamed_block(diagnosis: Diagnosis) -> str:
    if diagnosis.block_blame:
        return max(diagnosis.block_blame, key=lambda b: b.rank_share).block_id
    return "whole_agent"


def _fallback_picks(arch: ArchProfile, diagnosis: Diagnosis, task_properties: set[str]) -> list[StrategyPick]:
    """Return hardcoded archetype fallback picks, validated and deduplicated."""
    registered = set(all_names())
    archetype = arch.archetype
    candidates = FALLBACK.get(archetype, ["prompt-rewrite", "critic-insert"])
    target = _most_blamed_block(diagnosis)

    seen: set[str] = set()
    picks = []
    for name in candidates:
        if name in seen:
            continue
        if name not in registered:
            continue
        allowed, _ = validate_pick(name, task_properties)
        if not allowed:
            continue
        seen.add(name)
        picks.append(
            StrategyPick(
                strategy=name,
                target=target,
                expected_gain=0.1,
                rationale=f"Archetype fallback for {archetype} agent.",
                expected_cost=0,
            )
        )
    return picks


async def select_strategies(
    arch: ArchProfile,
    diagnosis: Diagnosis,
    rubric: Rubric,
    task_properties: set[str],
    *,
    client: LLMClient | None = None,
    max_picks: int = 3,
) -> SelectStrategiesResponse:
    """Pick 2-3 optimization strategies for the given agent + diagnosis.

    1. Build catalog prompt (Appendix A format).
    2. Call Opus; parse JSON.
    3. Validate each pick against FORBIDDEN rules; veto failures.
    4. If vetoes occurred, retry once with veto context.
    5. If still empty after retry, use archetype fallback.
    """
    if client is None:
        client = LLMClient()

    registered = set(all_names())

    async def _call(extra: str = "") -> tuple[list[StrategyPick], str]:
        prompt = _build_prompt(arch, diagnosis, rubric, max_picks, extra)
        text = await client.complete(
            META_SELECTOR_MODEL,
            [{"role": "user", "content": prompt}],
            system=SELECTOR_SYSTEM,
            max_tokens=1500,
            temperature=0.2,
        )
        p = _parse_response(text)
        if p is None:
            return [], ""
        return _picks_from_parsed(p, registered), p.get("selector_reasoning", "")

    def _validate(candidates: list[StrategyPick]) -> tuple[list[StrategyPick], list[tuple[str, str]]]:
        valid, vetoed = [], []
        for pick in candidates:
            allowed, reason = validate_pick(pick.strategy, task_properties)
            (valid if allowed else vetoed).append(pick if allowed else (pick.strategy, reason))
        return valid, vetoed

    candidates, selector_reasoning = await _call()

    if not candidates and not selector_reasoning:
        # Unparseable response — go straight to fallback
        fallback = _fallback_picks(arch, diagnosis, task_properties)
        return SelectStrategiesResponse(picks=fallback, selector_reasoning="LLM response unparseable; using archetype fallback.")

    valid_picks, vetoed = _validate(candidates)

    if vetoed:
        veto_text = "\n".join(f"- {name}: VETOED — {reason}" for name, reason in vetoed)
        retry_candidates, retry_reasoning = await _call(
            f"IMPORTANT: These strategies were vetoed and MUST NOT be picked:\n{veto_text}\n\n"
        )
        if retry_reasoning:
            selector_reasoning = retry_reasoning
        valid_picks, _ = _validate(retry_candidates)

    if not valid_picks:
        logger.warning("Meta-selector: no valid picks after retry; using archetype fallback.")
        valid_picks = _fallback_picks(arch, diagnosis, task_properties)
        selector_reasoning = selector_reasoning or "No valid LLM picks; using archetype fallback."

    return SelectStrategiesResponse(picks=valid_picks[:max_picks], selector_reasoning=selector_reasoning)
