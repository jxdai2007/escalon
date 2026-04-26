"""Diagnosis — Layer A (SBC failure-mode classifier) + Layer B (JudgeFlow block-blame).

DESIGN §5.5. Layer A uses the zero-shot judge prompt from the Riddell et al. 2026
replication package (vendor/sbc-replication), trimmed to the top-8 modes that matter
for our 3 reference agents (see DESIGN §5.5 table + App G).

Layer B runs only when num_blocks > 1 and ≥ JUDGEFLOW_MIN_FAILURES failed traces exist.
Solo agents (Agent 1) get layer-A-only diagnosis.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from ..api.models import BlockBlame, CouncilDisagreement, CriterionDisagreement, FailureMode
from ..config import (
    JUDGEFLOW_JUDGE_MODEL,
    JUDGEFLOW_MIN_FAILURES,
    SBC_CLASSIFIER_MODEL,
)
from .client import LLMClient

# --- SBC top-8 modes (DESIGN §5.5 table + App G) ---

SBC_MODES: dict[str, dict[str, str]] = {
    "RF-01": {"name": "Fabricated evidence", "scope": "per-hypothesis",
             "component": "memory / retrieval"},
    "RF-04": {"name": "Temporal misordering", "scope": "per-hypothesis",
             "component": "planner"},
    "RF-05": {"name": "Spurious causal attribution", "scope": "per-hypothesis",
             "component": "planner"},
    "RF-08": {"name": "Evidential insufficiency", "scope": "per-hypothesis",
             "component": "reflection / critique"},
    "RF-09": {"name": "Failure to update belief", "scope": "full-trace",
             "component": "reflection / belief update"},
    "RF-12": {"name": "Repetition / stalling", "scope": "full-trace",
             "component": "planner / loop controller"},
    "RF-13": {"name": "Anchoring bias", "scope": "per-hypothesis",
             "component": "planner / hypothesis generator"},
    "RF-15": {"name": "Internal contradiction", "scope": "per-hypothesis",
             "component": "reflection / consistency checker"},
}

_MODE_ENUMERATED = "\n".join(
    f"- {mid}: {m['name']} ({m['scope']}) — typically implicates {m['component']}"
    for mid, m in SBC_MODES.items()
)


_SBC_SYSTEM = (
    "You are a rigorous agent failure-mode classifier. You analyse an agent's trajectory "
    "and identify which of 8 known failure modes fire. Return strict JSON only — no "
    "preamble, no code fences."
)

_SBC_PROMPT = """TASK:
{task_description}

AGENT TRAJECTORY (steps in order):
{trajectory}

FINAL OUTPUT:
{final_output}

CANDIDATE FAILURE MODES (top-8 from Riddell et al. 2026, arXiv 2601.22208):
{modes}

For each mode that fires with confidence ≥ 0.5, emit an entry. Be strict — high bar.
Return strict JSON:
{{"modes": [
  {{"id": "RF-01|RF-04|...", "confidence": 0.0..1.0, "evidence": "brief excerpt from trajectory"}}
]}}
"""

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def compute_council_disagreement(
    *,
    per_criterion_per_persona: dict[str, dict[str, float]],
    overall_scores: list[float],
) -> "CouncilDisagreement | None":
    """Compute the top-3 per-criterion disagreements + 95% CI of overall score.

    Args:
        per_criterion_per_persona: maps criterion_name -> {persona_name: mean_score}
        overall_scores: sample of overall variant scores for CI computation

    Returns None if inputs are empty.
    """
    import statistics

    if not per_criterion_per_persona or not overall_scores:
        return None

    # Per-criterion deltas
    per_crit: list[CriterionDisagreement] = []
    for crit, splits in per_criterion_per_persona.items():
        if not splits:
            continue
        vals = list(splits.values())
        delta = max(vals) - min(vals)
        per_crit.append(CriterionDisagreement(
            criterion=crit, persona_split=dict(splits), delta=delta,
        ))

    per_crit.sort(key=lambda x: x.delta, reverse=True)
    top = per_crit[:3]

    # 95% CI from overall scores. Use t-distribution approx via stdev.
    if len(overall_scores) >= 2:
        mean = statistics.fmean(overall_scores)
        stdev = statistics.stdev(overall_scores)
        # 95% CI ≈ mean ± 1.96 * stdev/sqrt(n)
        margin = 1.96 * stdev / (len(overall_scores) ** 0.5)
        ci = (round(mean - margin, 4), round(mean + margin, 4))
    else:
        s = overall_scores[0]
        ci = (s, s)

    # One-line summary
    if top:
        first = top[0]
        sorted_personas = sorted(first.persona_split.items(), key=lambda kv: kv[1], reverse=True)
        hi_name, hi_score = sorted_personas[0]
        lo_name, lo_score = sorted_personas[-1]
        summary = (
            f"council split on {first.criterion}: "
            f"{hi_name} liked it ({hi_score:.1f}), "
            f"{lo_name} did not ({lo_score:.1f})"
        )
    else:
        summary = "council unanimous"

    return CouncilDisagreement(
        confidence_interval=ci,
        top_disagreements=top,
        summary=summary,
    )


@dataclass
class SBCHit:
    mode_id: str
    name: str
    component: str
    confidence: float
    evidence: str


@dataclass
class DiagnosisResult:
    failure_modes: list[FailureMode]
    block_blame: list[BlockBlame]
    root_cause: str
    compound_failure: bool = False
    sbc_hits: list[SBCHit] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    council_disagreement: CouncilDisagreement | None = None


class SBCClassifier:
    """Zero-shot SBC failure-mode classifier. DESIGN §5.5 Layer A."""

    def __init__(self, model: str = SBC_CLASSIFIER_MODEL, client: LLMClient | None = None) -> None:
        self.model = model
        self.client = client or LLMClient()

    async def classify_trace(
        self,
        task_description: str,
        trajectory_steps: list[str],
        final_output: str,
    ) -> list[SBCHit]:
        prompt = _SBC_PROMPT.format(
            task_description=task_description,
            trajectory="\n---\n".join(s[:800] for s in trajectory_steps),
            final_output=final_output[:2000],
            modes=_MODE_ENUMERATED,
        )
        raw = await self.client.complete(
            self.model,
            [{"role": "user", "content": prompt}],
            max_tokens=600,
            temperature=0.0,
            system=_SBC_SYSTEM,
        )
        return _parse_sbc_hits(raw)


def _parse_sbc_hits(raw: str) -> list[SBCHit]:
    try:
        m = _JSON_RE.search(raw)
        if not m:
            return []
        obj = json.loads(m.group(0))
        modes = obj.get("modes", []) if isinstance(obj, dict) else []
        if not isinstance(modes, list):
            return []
        hits: list[SBCHit] = []
        for entry in modes:
            if not isinstance(entry, dict):
                continue
            mid = str(entry.get("id", "")).strip()
            if mid not in SBC_MODES:
                continue
            info = SBC_MODES[mid]
            hits.append(SBCHit(
                mode_id=mid,
                name=info["name"],
                component=info["component"],
                confidence=max(0.0, min(1.0, float(entry.get("confidence", 0.0)))),
                evidence=str(entry.get("evidence", ""))[:240],
            ))
        return hits
    except (json.JSONDecodeError, ValueError, TypeError):
        return []


# --- Layer B: JudgeFlow block-level blame ---

_JF_SYSTEM = (
    "You judge an agent workflow that failed. You rank its blocks by responsibility "
    "for the failure. Return strict JSON only."
)

_JF_PROMPT = """You are judging an agent workflow that FAILED at its task.

TASK:
{task_description}

REFERENCE CRITERIA:
{rubric_criteria}

WORKFLOW BLOCKS (execution order):
{blocks}

FINAL OUTPUT:
{final_output}

RUBRIC SCORE: {score} (below threshold {epsilon}; this run failed)

Rank the blocks from most responsible for the failure (rank 1) to least responsible
(rank {m}). For each block consider:
- Did its output contain the critical deviation?
- Counterfactually, if this block had been correct, would the final output have passed?
- Is this block the root cause or propagating an upstream mistake?

Each rank 1..{m} assigned to exactly one block (strict permutation).

Return strict JSON:
{{
  "reasoning": "1-3 sentences",
  "ranks": [
    {{"block_id": "...", "rank": 1, "why": "..."}},
    ...
  ]
}}
"""


@dataclass
class BlockPermutation:
    order: list[str]  # block_ids from rank 1 (most responsible) to rank M (least)
    reasoning: str


class JudgeFlowBlame:
    """Block-level responsibility scoring. DESIGN §5.5 Layer B."""

    def __init__(self, model: str = JUDGEFLOW_JUDGE_MODEL, client: LLMClient | None = None) -> None:
        self.model = model
        self.client = client or LLMClient()

    async def rank_one_failure(
        self,
        task_description: str,
        rubric_criteria: list[str],
        blocks: list[dict[str, str]],  # [{block_id, name, input_summary, output_summary}]
        final_output: str,
        score: float,
        epsilon: float,
    ) -> BlockPermutation | None:
        if len(blocks) < 2:
            return None
        block_lines = "\n".join(
            f"- [{i+1}] {b.get('block_id','?')} ({b.get('name','')}) "
            f"in=«{b.get('input_summary','')[:160]}» out=«{b.get('output_summary','')[:160]}»"
            for i, b in enumerate(blocks)
        )
        prompt = _JF_PROMPT.format(
            task_description=task_description,
            rubric_criteria="\n".join(f"- {c}" for c in rubric_criteria),
            blocks=block_lines,
            final_output=final_output[:1500],
            score=score,
            epsilon=epsilon,
            m=len(blocks),
        )
        raw = await self.client.complete(
            self.model,
            [{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.0,
            system=_JF_SYSTEM,
        )
        return _parse_jf_perm(raw, [b.get("block_id", "") for b in blocks])

    async def blame(
        self,
        failed_runs: list[dict[str, Any]],
        epsilon: float,
    ) -> list[BlockBlame]:
        """Aggregate rank permutations across ≥ JUDGEFLOW_MIN_FAILURES failures.

        Each failed_run is {task_description, rubric_criteria, blocks, final_output, score}.
        Aggregation (DESIGN §5.5 Layer B): `B_sel = argmin_b Σ_t rank_b^(t)`.
        We also emit a normalized share per block for the API response.
        """
        if len(failed_runs) < JUDGEFLOW_MIN_FAILURES:
            return []

        perm_tasks = [
            self.rank_one_failure(
                r["task_description"],
                r["rubric_criteria"],
                r["blocks"],
                r["final_output"],
                r["score"],
                epsilon,
            )
            for r in failed_runs
        ]
        perms = await asyncio.gather(*perm_tasks, return_exceptions=True)

        rank_sum: dict[str, float] = defaultdict(float)
        seen: dict[str, int] = defaultdict(int)
        for p in perms:
            if isinstance(p, Exception) or p is None:
                continue
            for rank, bid in enumerate(p.order, start=1):
                rank_sum[bid] += rank
                seen[bid] += 1

        if not rank_sum:
            return []

        # Lower mean rank = more responsible. Normalize to a share in [0, 1] that sums to 1.
        mean_rank = {bid: rank_sum[bid] / max(seen[bid], 1) for bid in rank_sum}
        # Invert: share ∝ (max_rank + 1 - mean_rank).
        max_r = max(mean_rank.values())
        inv = {bid: (max_r + 1 - r) for bid, r in mean_rank.items()}
        tot = sum(inv.values()) or 1.0
        return sorted(
            [BlockBlame(block_id=bid, rank_share=round(v / tot, 4)) for bid, v in inv.items()],
            key=lambda b: -b.rank_share,
        )


def _parse_jf_perm(raw: str, valid_ids: list[str]) -> BlockPermutation | None:
    try:
        m = _JSON_RE.search(raw)
        if not m:
            return None
        obj = json.loads(m.group(0))
        entries = obj.get("ranks", [])
        ordered = sorted(entries, key=lambda e: int(e.get("rank", 999)))
        ids = [str(e.get("block_id", "")) for e in ordered]
        # Must be strict permutation of valid_ids.
        if sorted(ids) != sorted(valid_ids):
            return None
        return BlockPermutation(order=ids, reasoning=str(obj.get("reasoning", ""))[:240])
    except (json.JSONDecodeError, ValueError, TypeError):
        return None


# --- Combined diagnosis entry point ---

async def run_diagnosis(
    *,
    task_description: str,
    rubric_criteria: list[str],
    traces: list[dict[str, Any]],
    failed_traces: list[dict[str, Any]],
    epsilon: float,
    num_blocks: int,
    council_output: dict[str, Any] | None = None,
) -> DiagnosisResult:
    """Run Layer A on every failing trace + Layer B if multi-block and ≥ min failures.

    Returns a Diagnosis compatible with the /diagnose API response. Populates
    failure_modes from SBC hits (aggregated across traces) + block_blame from JudgeFlow.
    """
    sbc = SBCClassifier()
    jf = JudgeFlowBlame()

    # Layer A — classify each failing trace in parallel.
    a_tasks = [
        sbc.classify_trace(
            task_description=task_description,
            trajectory_steps=t.get("trajectory_steps", []),
            final_output=t.get("final_output", ""),
        )
        for t in failed_traces
    ]
    per_trace_hits = await asyncio.gather(*a_tasks, return_exceptions=True)

    # Aggregate: sum confidence per mode-id across traces.
    agg_conf: dict[str, float] = defaultdict(float)
    agg_hits: dict[str, SBCHit] = {}
    for hits in per_trace_hits:
        if isinstance(hits, Exception):
            continue
        for h in hits:  # type: ignore[union-attr]
            agg_conf[h.mode_id] += h.confidence
            if h.mode_id not in agg_hits or h.confidence > agg_hits[h.mode_id].confidence:
                agg_hits[h.mode_id] = h

    # Convert to API FailureMode objects (severity from aggregated confidence).
    failure_modes: list[FailureMode] = []
    for mid, total_conf in sorted(agg_conf.items(), key=lambda x: -x[1]):
        sev = "high" if total_conf >= 2.0 else ("medium" if total_conf >= 1.0 else "low")
        h = agg_hits[mid]
        failure_modes.append(FailureMode(
            component=h.component,
            symptom=f"{mid} {h.name}",
            severity=sev,  # type: ignore[arg-type]
            evidence=[h.evidence],
        ))

    compound = sum(1 for c in agg_conf.values() if c >= 1.0) >= 2

    # Layer B — JudgeFlow (only if multi-block).
    block_blame: list[BlockBlame] = []
    if num_blocks > 1:
        block_blame = await jf.blame(failed_traces, epsilon)

    root_cause = _root_cause_sentence(failure_modes, block_blame)

    # NEW: populate council_disagreement from council output (Task 4).
    council_disagreement = None
    if council_output is not None:
        council_disagreement = compute_council_disagreement(
            per_criterion_per_persona=council_output.get("per_criterion_per_persona", {}),
            overall_scores=council_output.get("sample_scores", []),
        )

    return DiagnosisResult(
        failure_modes=failure_modes,
        block_blame=block_blame,
        root_cause=root_cause,
        compound_failure=compound,
        sbc_hits=list(agg_hits.values()),
        meta={
            "n_traces": len(traces),
            "n_failed": len(failed_traces),
            "epsilon": epsilon,
            "layer_b_run": num_blocks > 1 and len(failed_traces) >= JUDGEFLOW_MIN_FAILURES,
        },
        council_disagreement=council_disagreement,
    )


def _root_cause_sentence(modes: list[FailureMode], blame: list[BlockBlame]) -> str:
    if not modes and not blame:
        return "no clear failure pattern detected"
    parts: list[str] = []
    if modes:
        top = modes[0]
        parts.append(f"primary failure: {top.symptom} at {top.component}")
    if blame:
        hot = blame[0]
        parts.append(f"{hot.block_id} carries {hot.rank_share:.0%} of block-level blame")
    return "; ".join(parts)
