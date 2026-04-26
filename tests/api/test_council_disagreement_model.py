"""Pydantic schema test for council disagreement (Task 3)."""
from __future__ import annotations

from escalon.api.models import (
    CouncilDisagreement,
    CriterionDisagreement,
    Diagnosis,
)


def test_criterion_disagreement_shape():
    cd = CriterionDisagreement(
        criterion="humor",
        persona_split={"snark": 4.2, "literal": 1.8},
        delta=2.4,
    )
    assert cd.criterion == "humor"
    assert cd.persona_split == {"snark": 4.2, "literal": 1.8}
    assert cd.delta == 2.4


def test_council_disagreement_shape():
    cd = CouncilDisagreement(
        confidence_interval=(0.6, 0.8),
        top_disagreements=[
            CriterionDisagreement(criterion="humor", persona_split={"a": 4.0, "b": 2.0}, delta=2.0),
        ],
        summary="snark loved it (4.0), literal hated it (2.0)",
    )
    assert cd.confidence_interval == (0.6, 0.8)
    assert len(cd.top_disagreements) == 1
    assert cd.summary.startswith("snark loved")


def test_diagnosis_council_disagreement_optional():
    # default None — back-compat with existing callers
    d = Diagnosis(failure_modes=[], block_blame=[], root_cause="x")
    assert d.council_disagreement is None

    cd = CouncilDisagreement(
        confidence_interval=(0.5, 0.7), top_disagreements=[], summary="ok",
    )
    d2 = Diagnosis(failure_modes=[], block_blame=[], root_cause="x", council_disagreement=cd)
    assert d2.council_disagreement is cd
