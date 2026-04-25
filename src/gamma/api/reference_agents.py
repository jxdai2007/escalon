"""Reference agent catalog for the wizard. Spec §7.2."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Query

router = APIRouter(prefix="/api", tags=["reference-agents"])

_DATA_DIR = Path(__file__).parent.parent.parent.parent / "data"

_FALLBACK_BATCHES = {
    "humor": [
        {"input": "Two fish swimming near a 'No Fishing' sign"},
        {"input": "A dog at a cocktail party wearing a tiny tie"},
        {"input": "Office worker whose computer screen shows 'Have you tried unplugging yourself?'"},
    ],
    "coder": [
        {"input": "def add(a, b):\n    '''Return a + b.'''", "ideal_output": "return a + b"},
        {"input": "def is_even(n):\n    '''True if n is even.'''", "ideal_output": "return n % 2 == 0"},
    ],
    "rag": [
        {"input": "What country is the river that flows through Paris located in?", "ideal_output": "France"},
    ],
}

_ALT_NAMES = {
    "humor": ["humor_nyer.jsonl", "humor_newyorker.jsonl"],
    "coder": ["humaneval.jsonl"],
    "rag": ["hotpotqa.jsonl"],
}


def _load_json(path: Path) -> list[dict]:
    """Load JSON file."""
    with path.open() as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def _load_jsonl(path: Path) -> list[dict]:
    """Load JSONL file (one JSON object per line)."""
    rows = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _load_batch(agent_id: str, n: int = 20) -> list[dict]:
    """
    Load evaluation batch for an agent.

    Try {agent_id}_eval.json, then .jsonl. Falls back to hardcoded samples.
    Also tries alternate names used by Task 2 agent.

    Args:
        agent_id: Agent identifier (humor, coder, rag).
        n: Maximum entries to return.

    Returns:
        List of evaluation samples.
    """
    # Try standard naming: {agent_id}_eval.json or .jsonl
    for ext, loader in [(".json", _load_json), (".jsonl", _load_jsonl)]:
        path = _DATA_DIR / f"{agent_id}_eval{ext}"
        if path.exists():
            try:
                rows = loader(path)
                if rows:
                    return rows[:n]
            except Exception:
                pass

    # Try alternate names from Task 2 agent
    for fname in _ALT_NAMES.get(agent_id, []):
        path = _DATA_DIR / fname
        if path.exists():
            try:
                rows = _load_jsonl(path)
                if rows:
                    return rows[:n]
            except Exception:
                pass

    # Fallback to hardcoded samples
    return _FALLBACK_BATCHES.get(agent_id, [])


_REFERENCE_META = [
    {
        "agent_id": "humor",
        "archetype": "solo",
        "task_description": "Write a funny caption for a New Yorker cartoon given its scene description.",
    },
    {
        "agent_id": "coder",
        "archetype": "multi-agent",
        "task_description": "Solve HumanEval-style Python function problems given a docstring and signature.",
    },
    {
        "agent_id": "rag",
        "archetype": "tool-heavy",
        "task_description": "Answer multi-hop factoid questions using search and lookup tools (HotpotQA style).",
    },
]

REFERENCE_AGENTS = [
    {**meta, "default_eval_batch": _load_batch(meta["agent_id"])}
    for meta in _REFERENCE_META
]


DATASETS = [
    {
        "dataset_id": "humaneval",
        "name": "HumanEval",
        "source": "huggingface:openai_humaneval",
        "n_samples": 164,
        "keywords": ["humaneval", "python", "code", "coding", "solve", "function"],
    },
    {
        "dataset_id": "hotpotqa",
        "name": "HotpotQA (distractor)",
        "source": "huggingface:hotpot_qa",
        "n_samples": 7405,
        "keywords": ["hotpotqa", "multi-hop", "factoid", "question", "answering"],
    },
    {
        "dataset_id": "newyorker-captions",
        "name": "New Yorker Caption Contest",
        "source": "huggingface:yguooo/newyorker_caption_ranking",
        "n_samples": 250,
        "keywords": ["humor", "caption", "cartoon", "new yorker", "joke", "funny"],
    },
]


@router.get("/reference-agents")
async def list_reference_agents() -> dict:
    return {"agents": REFERENCE_AGENTS}


@router.get("/datasets/match")
async def match_datasets(task: str = Query(..., min_length=4)) -> dict:
    task_lower = task.lower()
    results = []
    for ds in DATASETS:
        hits = sum(1 for kw in ds["keywords"] if kw in task_lower)
        if hits == 0:
            continue
        results.append({
            "dataset_id": ds["dataset_id"],
            "name": ds["name"],
            "source": ds["source"],
            "n_samples": ds["n_samples"],
            "confidence": min(hits / len(ds["keywords"]) * 2, 1.0),
        })
    results.sort(key=lambda m: -m["confidence"])
    return {"matches": results}
