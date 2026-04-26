"""Seeded Single-Elimination tournament — ArenaRL port. DESIGN §5.4.

Total 2(N-1) judge calls = 38 for N=20. Phase 1 anchor seeding; Phase 2 elim bracket.
Rank-based quantile rewards + standardized advantages (Eq. 6, 7).

Deep-read correction: ArenaRL does NOT use Bradley-Terry in the hot path and does NOT
use Adaptive Swiss. See DESIGN §5.4 for the bt_fit post-hoc helper.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .judge_panel import JudgePanel, PairwiseResult


@dataclass
class TournamentResult:
    """Outputs ordered best→worst, with matching rewards / advantages."""

    ranked: list[str]
    rewards: list[float]       # quantile reward r_i = 1 - rank_i / (N-1)
    advantages: list[float]    # standardized: (r - mean) / (std + eps)
    n_judge_calls: int
    pairwise_log: list[dict]   # for audit / ablation


async def run_tournament(
    query: str,
    outputs: Sequence[str],
    panel: JudgePanel,
    *,
    criterion: str = "overall quality",
) -> TournamentResult:
    """Seeded single-elim tournament over `outputs` using `panel` as judge.

    Args:
        query: the shared task/query (all outputs were produced for this).
        outputs: N candidate outputs to rank. Outputs[0] is used as the anchor seed.
        panel: JudgePanel instance (runs position-swap internally).
        criterion: text criterion passed to each pairwise judge call.

    Returns:
        TournamentResult with ranked outputs + rewards + advantages.
    """
    n = len(outputs)
    if n < 2:
        return TournamentResult(
            ranked=list(outputs),
            rewards=[1.0] * n,
            advantages=[0.0] * n,
            n_judge_calls=0,
            pairwise_log=[],
        )

    log: list[dict] = []

    # --- Phase 1: anchor-based seeding (N-1 pairwise calls).
    # Anchor = outputs[0]. Score everyone else against it. Seeding = relative "how much
    # better than anchor" (positive) → (negative).
    anchor = outputs[0]
    anchor_scores: list[tuple[int, float]] = [(0, 0.0)]  # anchor itself
    for i in range(1, n):
        res = await panel.pairwise(query, anchor, outputs[i], criterion)
        score = _verdict_to_score(res, anchor_is_a=True)
        anchor_scores.append((i, score))
        log.append({"phase": "seed", "i": i, "verdict": res.verdict, "score": score})

    # Sort desc by score; seed 1 = highest (anchor-beater), etc.
    seeded_idx = [i for i, _ in sorted(anchor_scores, key=lambda x: -x[1])]

    # --- Phase 2: single-elimination bracket (N-1 pairwise calls).
    # depth[i] = number of rounds output i survived. Higher = better.
    depth = {i: 0 for i in range(n)}
    survivors = list(seeded_idx)
    round_num = 0
    while len(survivors) > 1:
        round_num += 1
        next_round: list[int] = []
        # Seeded pairing: highest vs lowest, 2nd-highest vs 2nd-lowest...
        paired = _seeded_pairs(survivors)
        for a_idx, b_idx in paired:
            if b_idx is None:  # bye (odd count)
                depth[a_idx] += 1
                next_round.append(a_idx)
                continue
            res = await panel.pairwise(query, outputs[a_idx], outputs[b_idx], criterion)
            winner = a_idx if res.verdict == "A" else (b_idx if res.verdict == "B" else a_idx)
            depth[winner] += 1
            next_round.append(winner)
            log.append(
                {"phase": "elim", "round": round_num, "a": a_idx, "b": b_idx,
                 "verdict": res.verdict, "winner": winner}
            )
        survivors = next_round

    # Final ranking: sort by depth desc, break ties by anchor-seed order.
    seed_pos = {idx: pos for pos, idx in enumerate(seeded_idx)}
    final_order = sorted(range(n), key=lambda i: (-depth[i], seed_pos[i]))

    ranked_outputs = [outputs[i] for i in final_order]
    rewards = [1.0 - rank / (n - 1) for rank in range(n)]
    arr = np.asarray(rewards, dtype=float)
    advantages = ((arr - arr.mean()) / (arr.std() + 1e-8)).tolist()

    return TournamentResult(
        ranked=ranked_outputs,
        rewards=rewards,
        advantages=advantages,
        n_judge_calls=2 * (n - 1),
        pairwise_log=log,
    )


def _verdict_to_score(res: PairwiseResult, *, anchor_is_a: bool) -> float:
    """Convert panel verdict into a signed score centred on 0 (tie)."""
    if res.verdict == "tie":
        return 0.0
    anchor_won = (res.verdict == "A") == anchor_is_a
    # The non-anchor's score increases when anchor loses.
    return -res.confidence if anchor_won else res.confidence


def _seeded_pairs(survivors: list[int]) -> list[tuple[int, int | None]]:
    """Pair seed 1 with seed N, seed 2 with seed N-1, etc. Odd count → last gets bye."""
    n = len(survivors)
    pairs: list[tuple[int, int | None]] = []
    i, j = 0, n - 1
    while i < j:
        pairs.append((survivors[i], survivors[j]))
        i += 1
        j -= 1
    if i == j:
        pairs.append((survivors[i], None))
    return pairs


def fit_bradley_terry(win_matrix: np.ndarray) -> np.ndarray:
    """Optional post-hoc Bradley-Terry log-strengths for cross-batch comparability.

    win_matrix[i, j] = times i beat j. Returns log-strengths theta (length N, mean 0).
    """
    from scipy.optimize import minimize

    w = np.asarray(win_matrix, dtype=float)
    n = w.shape[0]

    def neg_ll(theta: np.ndarray) -> float:
        ll = 0.0
        for i in range(n):
            for j in range(n):
                if w[i, j] > 0:
                    ll += w[i, j] * (theta[i] - np.logaddexp(theta[i], theta[j]))
        return -float(ll)

    res = minimize(neg_ll, np.zeros(n), method="L-BFGS-B")
    theta = res.x - res.x.mean()
    return theta
