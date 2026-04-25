"""PoLL + MT-Bench hybrid judge panel. DESIGN §5.3.

PoLL (Verga et al. 2024, arXiv 2404.18796) — composition-as-debiasing via diverse-family panel.
MT-Bench (Zheng et al. 2023, arXiv 2306.05685) — position-swap via pairwise comparison A↔B.

Decision rule: only judges whose verdict is consistent across position swap are kept.
If <2 judges agree after swap-filter → tie.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from ..config import JUDGE_PANEL_MODELS
from .client import LLMClient

Verdict = Literal["A", "B", "tie"]


@dataclass
class PairwiseResult:
    verdict: Verdict
    confidence: float  # fraction of judges that survived swap filter AND agreed
    per_judge: list[dict[str, str]]  # raw judge outputs for audit
    swap_bias_rate: float  # fraction of judges that flipped on swap


_JUDGE_SYSTEM = (
    "You are an impartial judge. Compare two candidate outputs against a criterion. "
    "Return strict JSON only: {\"verdict\": \"A\" | \"B\" | \"tie\", \"reason\": \"...\"}. "
    "No preamble, no code fences."
)

_PROMPT_TEMPLATE = """TASK / QUERY:
{query}

CRITERION:
{criterion}

OUTPUT A:
{output_a}

OUTPUT B:
{output_b}

Judge which output is better on this criterion. Return strict JSON:
{{"verdict": "A" | "B" | "tie", "reason": "one short sentence"}}
"""


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


# Fallback patterns — unique strings the system prompt asks judges to emit.
# Tight: won't false-match prose about "Output A" content.
_VERDICT_KV = re.compile(r'"verdict"\s*:\s*"(A|B|tie)"', re.IGNORECASE)
_VERDICT_PHRASE = re.compile(
    r"\b(?:verdict|winner|answer)\s*(?:is|=|:)\s*\"?(A|B|tie)\b",
    re.IGNORECASE,
)


def _parse_verdict(raw: str) -> tuple[Verdict, str]:
    """Extract verdict. Prefer JSON; fall back to verdict-key or verdict-phrase scan.

    Natural-language fallback covers judges whose token limit clipped the JSON
    mid-generation (observed on gemini/gemini-2.5-flash via OpenAI-compat).
    """
    try:
        m = _JSON_RE.search(raw)
        if m:
            obj = json.loads(m.group(0))
            v = str(obj.get("verdict", "tie")).strip().upper()
            reason = str(obj.get("reason", ""))[:200]
            if v in ("A", "B"):
                return v, reason  # type: ignore[return-value]
            if v == "TIE":
                return "tie", reason
    except (json.JSONDecodeError, ValueError):
        pass
    # Fallback 1: regex over raw for `"verdict": "A"` — catches truncated JSON before the closing brace.
    m2 = _VERDICT_KV.search(raw)
    if m2:
        v = m2.group(1).upper()
        return ("tie" if v == "TIE" else v), f"recovered-kv: {raw[:120]}"  # type: ignore[return-value]
    # Fallback 2: prose phrase "verdict is A".
    m3 = _VERDICT_PHRASE.search(raw)
    if m3:
        v = m3.group(1).upper()
        return ("tie" if v == "TIE" else v), f"recovered-phrase: {raw[:120]}"  # type: ignore[return-value]
    return "tie", raw[:200]


class JudgePanel:
    """3-judge panel with position-swap gating. DESIGN §5.3."""

    def __init__(
        self,
        models: tuple[str, ...] = JUDGE_PANEL_MODELS,
        client: LLMClient | None = None,
    ) -> None:
        self.models = models
        self.client = client or LLMClient()

    async def _one_call(self, model: str, query: str, a: str, b: str, criterion: str) -> tuple[Verdict, str]:
        prompt = _PROMPT_TEMPLATE.format(query=query, criterion=criterion, output_a=a, output_b=b)
        raw = await self.client.complete(
            model,
            [{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.0,
            system=_JUDGE_SYSTEM,
        )
        return _parse_verdict(raw)

    async def pairwise(
        self,
        query: str,
        output_a: str,
        output_b: str,
        criterion: str,
    ) -> PairwiseResult:
        """Compare A vs B under `criterion` with full position-swap gating.

        Implements DESIGN §5.3 judge_pairwise: for each judge, call with (A,B) then (B,A).
        If swapping flips the judge's verdict → position bias → discard that judge.
        Keep swap-consistent votes, majority wins, tie if <2 survivors agree.
        """
        # Fire all 2×N calls in parallel.
        fwd_tasks = [self._one_call(m, query, output_a, output_b, criterion) for m in self.models]
        swp_tasks = [self._one_call(m, query, output_b, output_a, criterion) for m in self.models]
        fwd = await asyncio.gather(*fwd_tasks, return_exceptions=True)
        swp = await asyncio.gather(*swp_tasks, return_exceptions=True)

        kept: list[Verdict] = []
        flips = 0
        per_judge: list[dict[str, str]] = []
        for model, f, s in zip(self.models, fwd, swp, strict=True):
            if isinstance(f, Exception) or isinstance(s, Exception):
                per_judge.append({"model": model, "error": str(f if isinstance(f, Exception) else s)[:120]})
                continue
            v_fwd, r_fwd = f  # type: ignore[misc]
            v_swp, _ = s  # type: ignore[misc]
            # After swap, an unbiased judge flips the label (A↔B). A tie should stay tie.
            flipped_label = {"A": "B", "B": "A", "tie": "tie"}[v_swp]
            if v_fwd == flipped_label:
                # Position-consistent — keep the forward verdict.
                kept.append(v_fwd)
                per_judge.append({"model": model, "verdict": v_fwd, "reason": r_fwd[:120]})
            else:
                flips += 1
                per_judge.append({"model": model, "verdict": "FLIPPED", "fwd": v_fwd, "swp": v_swp})

        n = len(self.models)
        swap_bias_rate = flips / n if n else 0.0

        if len(kept) < 2:
            return PairwiseResult("tie", 0.0, per_judge, swap_bias_rate)

        counts = Counter(kept)
        top, top_n = counts.most_common(1)[0]
        # Require strict majority of kept votes; else tie.
        if top_n * 2 <= len(kept):
            return PairwiseResult("tie", 0.0, per_judge, swap_bias_rate)
        return PairwiseResult(top, top_n / n, per_judge, swap_bias_rate)  # type: ignore[arg-type]
