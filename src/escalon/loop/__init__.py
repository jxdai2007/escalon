"""escalon autoresearch loop.

See docs/superpowers/specs/2026-04-24-autoresearch-loop-design.md
"""

from __future__ import annotations

from .config import (
    AgentVersion,
    Budget,
    HaltReason,
    LoopConfig,
    LoopMode,
    LoopResult,
    UserDirective,
)
from .engine import run_loop
from .errors import BuildError, LoopHalt
from .events import EVENT_KINDS, Event, EventEmitter
from .lineage import LineageNode, LineageTree
from .state import LoopState, measure_noise_floor
from .strategy_adapter import apply_strategy as apply_strategy_via_adapter

__all__ = [
    "AgentVersion",
    "BuildError",
    "Budget",
    "EVENT_KINDS",
    "Event",
    "EventEmitter",
    "HaltReason",
    "LineageNode",
    "LineageTree",
    "LoopConfig",
    "LoopHalt",
    "LoopMode",
    "LoopResult",
    "LoopState",
    "UserDirective",
    "apply_strategy_via_adapter",
    "measure_noise_floor",
    "run_loop",
]
