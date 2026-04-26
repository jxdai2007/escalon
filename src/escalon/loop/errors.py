"""Loop-specific exceptions. Spec §3, §6.2."""

from __future__ import annotations


class BuildError(Exception):
    """Raised by Strategy.apply() when a mutation cannot be produced. Spec §3."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class LoopHalt(Exception):  # noqa: N818
    """Cooperative halt signal. Engine catches and finalizes cleanly."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason
