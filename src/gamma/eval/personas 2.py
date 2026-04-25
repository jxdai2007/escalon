from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Persona:
    name: str
    system: str


_PERSONAS_PATH = Path(__file__).parent / "personas.yaml"
_cache: list[Persona] | None = None


def load_personas(path: Path | None = None) -> list[Persona]:
    global _cache
    if _cache is not None and path is None:
        return _cache
    raw = yaml.safe_load((path or _PERSONAS_PATH).read_text())
    personas = [Persona(name=p["name"], system=p["system"]) for p in raw]
    if path is None:
        _cache = personas
    return personas
