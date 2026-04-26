"""EVENT_KINDS roster — declares the four D2 discovery event kinds reserved
for Phase 9. Spec §4.10 (D2 schema) + Phase 11 frontend declares them."""

from escalon.loop.events import EVENT_KINDS


def test_discovery_kinds_declared():
    expected = {
        "discovery_started",
        "discovery_finding",
        "discovery_completed",
        "strategy_proposed",
    }
    assert expected.issubset(EVENT_KINDS), (
        f"missing: {sorted(expected - EVENT_KINDS)}"
    )
