import pytest
from escalon.eval.council import Seat, SeatResult, aggregate_council


def _r(model, persona, score):
    return SeatResult(
        seat=Seat(model=model, persona=persona),
        score=score, justification="x", tokens_in=10, tokens_out=10,
    )


def test_aggregate_basic_stats():
    results = [
        _r("a", "p1", 0.5), _r("a", "p2", 0.6), _r("a", "p3", 0.7),
        _r("b", "p1", 0.4), _r("b", "p2", 0.8), _r("b", "p3", 0.9),
    ]
    agg = aggregate_council(results, n_intended=6)
    assert agg["n_returned"] == 6
    assert agg["n_intended"] == 6
    assert agg["mean"] == pytest.approx(sum([0.5, 0.6, 0.7, 0.4, 0.8, 0.9]) / 6)
    assert agg["median"] == pytest.approx(0.65)
    assert "std" in agg
    assert "p10" in agg
    assert "p90" in agg


def test_aggregate_per_model_means():
    results = [
        _r("a", "p1", 0.4), _r("a", "p2", 0.6),
        _r("b", "p1", 0.8), _r("b", "p2", 1.0),
    ]
    agg = aggregate_council(results, n_intended=4)
    assert agg["per_model_means"]["a"] == pytest.approx(0.5)
    assert agg["per_model_means"]["b"] == pytest.approx(0.9)


def test_aggregate_outliers_top_3():
    results = [_r(f"m{i}", "p1", float(i) / 10) for i in range(10)]
    agg = aggregate_council(results, n_intended=10)
    outliers = agg["outliers"]
    assert len(outliers) <= 3


def test_aggregate_consensus_flag():
    tight = [_r(f"m{i}", "p1", 0.7) for i in range(10)]
    spread = [_r(f"m{i}", "p1", float(i) / 10) for i in range(10)]
    assert aggregate_council(tight, n_intended=10)["consensus"] is True
    assert aggregate_council(spread, n_intended=10)["consensus"] is False
