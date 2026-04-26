"""Test that diagnose() populates Diagnosis.council_disagreement (Task 4)."""
from __future__ import annotations

import pytest

from escalon.api.models import Diagnosis
from escalon.eval.diagnose import compute_council_disagreement


def test_compute_council_disagreement_basic():
    """Given per-criterion-per-persona scores, computes top disagreements + summary."""
    per_criterion_per_persona = {
        "humor":       {"snark": 4.2, "literal": 1.8, "deadpan": 3.0},  # delta 2.4 — biggest
        "originality": {"snark": 3.5, "literal": 3.2, "deadpan": 3.4},  # delta 0.3
        "appropriate": {"snark": 4.0, "literal": 4.1, "deadpan": 3.9},  # delta 0.2
    }
    overall_scores = [0.65, 0.75, 0.70]  # samples for CI
    cd = compute_council_disagreement(
        per_criterion_per_persona=per_criterion_per_persona,
        overall_scores=overall_scores,
    )
    assert cd is not None
    # Top disagreement is humor with delta 2.4
    assert cd.top_disagreements[0].criterion == "humor"
    assert cd.top_disagreements[0].delta == pytest.approx(2.4)
    # Summary mentions humor
    assert "humor" in cd.summary.lower()
    # CI bounds are reasonable
    lo, hi = cd.confidence_interval
    assert lo <= 0.70 <= hi
    assert lo < hi


def test_compute_council_disagreement_empty():
    """Empty council output -> returns None."""
    cd = compute_council_disagreement(per_criterion_per_persona={}, overall_scores=[])
    assert cd is None


def test_compute_council_disagreement_at_most_3():
    """Limits top_disagreements to 3."""
    pcpp = {
        f"crit{i}": {"a": float(i), "b": 0.0}
        for i in range(5)
    }
    cd = compute_council_disagreement(per_criterion_per_persona=pcpp, overall_scores=[0.5])
    assert cd is not None
    assert len(cd.top_disagreements) <= 3
