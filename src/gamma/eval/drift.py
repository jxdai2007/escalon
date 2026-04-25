"""Drift detection between rubric and council per-criterion scoring.

Pure-function module. The engine calls these on layer-boundary to decide
whether rubric evolution should fire (Phase 4 plan).

`compute_drift(rubric, council)` — per-criterion absolute divergence.
`has_persistent_drift(layer_drifts, threshold, min_count)` — names of
criteria that drift > threshold across >= min_count traces.

The threshold scale is whatever the caller passes — typically 0-1 for the
normalized score path, 1-5 for raw per-criterion votes. The defaults
(threshold=0.6, min_count=3) match the v2 spec for the 1-5-difference scale
("council vote vs rubric vote, more than ~12% of the 1-5 range apart, on at
least 3 traces in a layer").
"""

from __future__ import annotations


def compute_drift(
    rubric_per_criterion: dict[str, float],
    council_per_criterion: dict[str, float],
) -> dict[str, float]:
    """Per-criterion absolute divergence between rubric and council scores.

    Only criteria present in BOTH inputs appear in the output.
    """
    return {
        name: abs(rubric_per_criterion[name] - council_per_criterion[name])
        for name in rubric_per_criterion
        if name in council_per_criterion
    }


def has_persistent_drift(
    layer_drifts: list[dict[str, float]],
    *,
    threshold: float = 0.6,
    min_count: int = 3,
) -> list[str]:
    """Return criterion names that drift > threshold across >= min_count traces.

    Strict greater-than: a value exactly == threshold is NOT counted as drifted.
    """
    if not layer_drifts:
        return []

    counts: dict[str, int] = {}
    for trace_drift in layer_drifts:
        for name, value in trace_drift.items():
            if value > threshold:
                counts[name] = counts.get(name, 0) + 1

    return [name for name, count in counts.items() if count >= min_count]
