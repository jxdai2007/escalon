"""Process-local pause registry for running loops. Phase 7.

Stores one asyncio.Event per loop_id. Convention: set = running, cleared = paused.
Default state is set (not paused) so a fresh engine doesn't block.

The engine awaits the event at iteration boundary — wait() returns immediately
when set, blocks until set when cleared. Pause/resume API endpoints toggle the
event and persist a `paused` column to the loops table for SSE-replay durability.
"""

from __future__ import annotations

import asyncio

_PAUSE_EVENTS: dict[str, asyncio.Event] = {}


def get_pause_event(loop_id: str) -> asyncio.Event:
    """Return the pause event for loop_id. Creates a fresh set() event on first access."""
    ev = _PAUSE_EVENTS.get(loop_id)
    if ev is None:
        ev = asyncio.Event()
        ev.set()
        _PAUSE_EVENTS[loop_id] = ev
    return ev


def pause(loop_id: str) -> None:
    """Clear the event so engine.wait() blocks at next iteration boundary."""
    get_pause_event(loop_id).clear()


def resume(loop_id: str) -> None:
    """Set the event so engine.wait() unblocks."""
    get_pause_event(loop_id).set()


def is_paused(loop_id: str) -> bool:
    """True if engine would block right now."""
    ev = _PAUSE_EVENTS.get(loop_id)
    return ev is not None and not ev.is_set()


def clear(loop_id: str) -> None:
    """Drop the event entirely. Use on loop finalize."""
    _PAUSE_EVENTS.pop(loop_id, None)


def reset_for_loop(loop_id: str) -> asyncio.Event:
    """Rebind the pause event to the current event loop, preserving logical state.

    asyncio.Event's internal Future is loop-bound. When run_loop starts in a new
    asyncio loop (as in pytest-asyncio's per-test loop), reusing a stale event
    from a prior loop causes wait() to block forever. Callers (engine startup)
    should invoke this so the event is fresh in the current loop. If the prior
    event was cleared (paused), we preserve that — so users who called
    pause(loop_id) before run_loop started still see the engine block.
    """
    prev = _PAUSE_EVENTS.get(loop_id)
    was_paused = prev is not None and not prev.is_set()
    ev = asyncio.Event()
    if not was_paused:
        ev.set()
    _PAUSE_EVENTS[loop_id] = ev
    return ev
