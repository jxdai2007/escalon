"""Strategy library v0. DESIGN §5.7.

Import side-effects register strategies in strategies.base._REGISTRY.
Consumers use `escalon.strategies.base.get(name)` to fetch.
"""

from __future__ import annotations

# Trigger registration by importing each strategy module.
from . import (  # noqa: F401
    context_compress,
    critic_insert,
    prompt_rewrite,
    self_consistency,
    self_refine,
)
from .base import Strategy, all_names, get, register  # noqa: F401
