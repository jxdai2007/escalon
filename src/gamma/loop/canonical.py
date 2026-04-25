"""Canonical form hashing for duplicate-variant detection. Spec §6.6."""

from __future__ import annotations

import hashlib
import re

from ..agents.base import AgentSpec

_WS = re.compile(r"\s+")


def _normalize(s: str) -> str:
    """Normalize whitespace: collapse multiple spaces and strip."""
    return _WS.sub(" ", s).strip()


def canonical_form(spec: AgentSpec) -> str:
    """Return a stable SHA256 hex digest over normalized (prompt, model, meta) of each block in order.

    Whitespace normalized in prompts. Block order preserved (topology matters).
    Agent-level meta excluded (runtime-only).

    Each block contributes: id|prompt|model|temperature|max_tokens|key1=val1,key2=val2...
    All blocks joined by newline, then SHA256 hashed.

    Args:
        spec: AgentSpec with blocks to canonicalize.

    Returns:
        SHA256 hexdigest as string.
    """
    parts: list[str] = []
    for b in spec.blocks:
        meta_kv = ",".join(f"{k}={b.meta[k]!r}" for k in sorted(b.meta.keys()))
        parts.append(
            f"{b.id}|{_normalize(b.prompt)}|{b.model}|{b.temperature}|{b.max_tokens}|{meta_kv}"
        )
    joined = "\n".join(parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()
