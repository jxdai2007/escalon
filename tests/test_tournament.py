"""Tests for tournament pure functions — bracket pairing + Bradley-Terry + verdict-to-score."""

from __future__ import annotations

import numpy as np
import pytest

from escalon.eval.judge_panel import PairwiseResult
from escalon.eval.tournament import _seeded_pairs, _verdict_to_score, fit_bradley_terry


def test_seeded_pairs_even() -> None:
    # 4 seeds → (1,4), (2,3)
    survivors = [10, 20, 30, 40]
    pairs = _seeded_pairs(survivors)
    assert pairs == [(10, 40), (20, 30)]


def test_seeded_pairs_odd_bye() -> None:
    # 5 seeds → (1,5), (2,4), 3 gets a bye
    survivors = [10, 20, 30, 40, 50]
    pairs = _seeded_pairs(survivors)
    assert pairs == [(10, 50), (20, 40), (30, None)]


def test_seeded_pairs_two() -> None:
    assert _seeded_pairs([7, 9]) == [(7, 9)]


def test_seeded_pairs_one() -> None:
    # Single survivor — no pairing, no bye needed (caller won't call in this state).
    assert _seeded_pairs([5]) == [(5, None)]


# --- verdict_to_score ---


def _res(verdict: str, conf: float = 0.67) -> PairwiseResult:
    return PairwiseResult(verdict=verdict, confidence=conf, per_judge=[], swap_bias_rate=0.0)  # type: ignore[arg-type]


def test_verdict_to_score_tie() -> None:
    assert _verdict_to_score(_res("tie"), anchor_is_a=True) == 0.0


def test_verdict_to_score_anchor_wins_is_negative_for_opponent() -> None:
    # anchor is A, A wins → non-anchor's score is negative (it lost)
    s = _verdict_to_score(_res("A", 0.67), anchor_is_a=True)
    assert s < 0


def test_verdict_to_score_opponent_wins_is_positive() -> None:
    # anchor is A, B wins → non-anchor scored positive
    s = _verdict_to_score(_res("B", 0.67), anchor_is_a=True)
    assert s > 0


def test_verdict_to_score_sign_symmetric() -> None:
    # If anchor_is_a flipped, the sign flips for the same verdict.
    a = _verdict_to_score(_res("A", 0.8), anchor_is_a=True)
    b = _verdict_to_score(_res("A", 0.8), anchor_is_a=False)
    assert a == pytest.approx(-b)


# --- Bradley-Terry ---


def test_bt_strict_ordering() -> None:
    # i beats j beats k → theta_i > theta_j > theta_k, sum ~ 0
    w = np.array([[0, 3, 3], [1, 0, 3], [0, 1, 0]], dtype=float)
    theta = fit_bradley_terry(w)
    assert theta[0] > theta[1] > theta[2]
    assert abs(theta.sum()) < 1e-6


def test_bt_symmetric_ties() -> None:
    # Equal wins both ways → thetas ~ equal
    w = np.array([[0, 3, 3], [3, 0, 3], [3, 3, 0]], dtype=float)
    theta = fit_bradley_terry(w)
    assert np.allclose(theta, 0.0, atol=1e-3)


def test_bt_handles_zero_wins_row() -> None:
    # A has all wins, B and C have no wins between each other → should still converge
    w = np.array([[0, 2, 2], [0, 0, 0], [0, 0, 0]], dtype=float)
    theta = fit_bradley_terry(w)
    assert theta[0] > theta[1]
    assert theta[0] > theta[2]
