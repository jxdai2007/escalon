"""Tests for escalon.eval.diagnose parsers + SBC mode consistency."""

from __future__ import annotations

from escalon.eval.diagnose import SBC_MODES, _parse_jf_perm, _parse_sbc_hits

# --- SBC hit parser ---


def test_parse_sbc_hits_valid() -> None:
    raw = (
        '{"modes":['
        '{"id":"RF-13","confidence":0.8,"evidence":"anchored on first idea"},'
        '{"id":"RF-08","confidence":0.6,"evidence":"insufficient evidence"}'
        ']}'
    )
    hits = _parse_sbc_hits(raw)
    assert [h.mode_id for h in hits] == ["RF-13", "RF-08"]
    assert hits[0].name == SBC_MODES["RF-13"]["name"]
    assert hits[0].component == SBC_MODES["RF-13"]["component"]
    assert 0.79 < hits[0].confidence < 0.81


def test_parse_sbc_hits_drops_unknown_ids() -> None:
    raw = '{"modes":[{"id":"RF-99","confidence":0.9,"evidence":"fake"}]}'
    hits = _parse_sbc_hits(raw)
    assert hits == []


def test_parse_sbc_hits_clamps_confidence() -> None:
    raw = '{"modes":[{"id":"RF-01","confidence":2.5,"evidence":"x"}]}'
    hits = _parse_sbc_hits(raw)
    assert hits[0].confidence == 1.0


def test_parse_sbc_hits_garbage() -> None:
    assert _parse_sbc_hits("no json here") == []
    assert _parse_sbc_hits("") == []
    assert _parse_sbc_hits('{"modes": "not a list"}') == []


def test_sbc_modes_table_shape() -> None:
    # Each mode must have name, scope, component
    for mid, m in SBC_MODES.items():
        assert mid.startswith("RF-")
        assert m["name"]
        assert m["scope"] in ("per-hypothesis", "full-trace")
        assert m["component"]


# --- JudgeFlow rank permutation parser ---


def test_parse_jf_perm_valid_strict_permutation() -> None:
    raw = (
        '{"reasoning":"coder made the deviation","ranks":['
        '{"block_id":"coder","rank":1,"why":"wrong fn"},'
        '{"block_id":"planner","rank":2,"why":"ok"},'
        '{"block_id":"tester","rank":3,"why":"downstream"}'
        ']}'
    )
    perm = _parse_jf_perm(raw, ["planner", "coder", "tester"])
    assert perm is not None
    assert perm.order == ["coder", "planner", "tester"]
    assert "deviation" in perm.reasoning


def test_parse_jf_perm_rejects_incomplete_permutation() -> None:
    # missing 'tester'
    raw = '{"ranks":[{"block_id":"coder","rank":1},{"block_id":"planner","rank":2}]}'
    perm = _parse_jf_perm(raw, ["planner", "coder", "tester"])
    assert perm is None


def test_parse_jf_perm_rejects_extra_block() -> None:
    raw = (
        '{"ranks":['
        '{"block_id":"coder","rank":1},'
        '{"block_id":"planner","rank":2},'
        '{"block_id":"tester","rank":3},'
        '{"block_id":"critic","rank":4}'
        ']}'
    )
    perm = _parse_jf_perm(raw, ["planner", "coder", "tester"])
    assert perm is None


def test_parse_jf_perm_garbage_returns_none() -> None:
    assert _parse_jf_perm("no json", ["a"]) is None
    assert _parse_jf_perm("", ["a"]) is None
