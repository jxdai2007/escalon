"""Reference agent catalog + dataset matcher for the wizard. Spec §7.2."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Body, Query
from pydantic import BaseModel, Field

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
    """Load evaluation batch for an agent. Tries data/ files then fallbacks."""
    for ext, loader in [(".json", _load_json), (".jsonl", _load_jsonl)]:
        path = _DATA_DIR / f"{agent_id}_eval{ext}"
        if path.exists():
            try:
                rows = loader(path)
                if rows:
                    return rows[:n]
            except Exception:
                pass

    for fname in _ALT_NAMES.get(agent_id, []):
        path = _DATA_DIR / fname
        if path.exists():
            try:
                rows = _load_jsonl(path)
                if rows:
                    return rows[:n]
            except Exception:
                pass

    return _FALLBACK_BATCHES.get(agent_id, [])


# Enriched metadata used by both /reference-agents and the wizard.
# Mirrors escalon-web/src/lib/escalon-data.ts REFERENCE_AGENTS shape so the
# frontend can render dataset/blocks/baseline/has_* without extra calls.
_REFERENCE_META = [
    {
        "agent_id": "humor",
        "name": "humor-captioner",
        "archetype": "solo",
        "blocks": ["captioner"],
        "task_description": "Write a funny caption for a New Yorker cartoon given its scene description.",
        "dataset": "newyorker-captions",
        "baseline_score": 0.42,
        "has_ground_truth": False,
        "has_multi_hop": False,
    },
    {
        "agent_id": "coder",
        "name": "humaneval-coder-3agent",
        "archetype": "multi-agent",
        "blocks": ["planner", "coder", "tester"],
        "task_description": "Solve HumanEval-style Python function problems given a docstring and signature.",
        "dataset": "humaneval",
        "baseline_score": 0.55,
        "has_ground_truth": True,
        "has_multi_hop": False,
    },
    {
        "agent_id": "rag",
        "name": "react-rag-hotpot",
        "archetype": "tool-heavy",
        "blocks": ["react_agent"],
        "task_description": "Answer multi-hop factoid questions using search and lookup tools (HotpotQA style).",
        "dataset": "hotpotqa",
        "baseline_score": 0.31,
        "has_ground_truth": True,
        "has_multi_hop": True,
    },
]

REFERENCE_AGENTS = [
    {**meta, "default_eval_batch": _load_batch(meta["agent_id"])}
    for meta in _REFERENCE_META
]


# Datasets the wizard can match against. Enriched with description + examples
# for the radio cards in step 2.
DATASETS = [
    {
        "dataset_id": "humaneval",
        "name": "HumanEval",
        "source": "huggingface:openai_humaneval",
        "n_samples": 164,
        "keywords": ["humaneval", "python", "code", "coding", "solve", "function"],
        "description": "164 hand-written programming problems with hidden unit tests. Pass@1 binary signal.",
        "has_ground_truth": True,
        "example_input": "def has_close_elements(numbers, threshold): ...",
        "example_output": "any(abs(a-b) < threshold for i,a in enumerate(numbers) for b in numbers[i+1:])",
    },
    {
        "dataset_id": "hotpotqa",
        "name": "HotpotQA (distractor)",
        "source": "huggingface:hotpot_qa",
        "n_samples": 7405,
        "keywords": ["hotpotqa", "multi-hop", "factoid", "question", "answering", "wikipedia"],
        "description": "Multi-hop factoid QA over Wikipedia paragraphs with distractors. Exact-match scoring.",
        "has_ground_truth": True,
        "example_input": "Were Scott Derrickson and Ed Wood of the same nationality?",
        "example_output": "yes",
    },
    {
        "dataset_id": "newyorker-captions",
        "name": "New Yorker Caption Contest",
        "source": "huggingface:yguooo/newyorker_caption_ranking",
        "n_samples": 250,
        "keywords": ["humor", "caption", "cartoon", "new yorker", "joke", "funny", "humorous"],
        "description": "Cartoon scene descriptions with crowdsourced caption rankings. Judge-only scoring.",
        "has_ground_truth": False,
        "example_input": "[cartoon: two penguins at an ATM, one says...] caption?",
        "example_output": "—I told you the rates here were ridiculous.",
    },
]


def _agent_response(meta: dict) -> dict:
    """Frontend-facing reference agent shape (drops default_eval_batch)."""
    return {
        "id": meta["agent_id"],
        "agent_id": meta["agent_id"],  # back-compat for old tests
        "name": meta["name"],
        "archetype": meta["archetype"],
        "blocks": meta["blocks"],
        "task_description": meta["task_description"],
        "dataset": meta["dataset"],
        "baseline_score": meta["baseline_score"],
        "has_ground_truth": meta["has_ground_truth"],
        "has_multi_hop": meta["has_multi_hop"],
        "default_eval_batch": _load_batch(meta["agent_id"]),  # back-compat
    }


@router.get("/reference-agents")
async def list_reference_agents() -> dict:
    return {"agents": [_agent_response(meta) for meta in _REFERENCE_META]}


def _match_response(ds: dict, hits: int) -> dict:
    """Frontend-facing dataset match shape."""
    confidence = min(hits / len(ds["keywords"]) * 2, 1.0)
    return {
        "dataset_id": ds["dataset_id"],
        "name": ds["name"],
        "source": ds["source"],
        "n_samples": ds["n_samples"],   # back-compat
        "size": ds["n_samples"],        # frontend field
        "confidence": confidence,        # back-compat
        "similarity": confidence,        # frontend field
        "description": ds["description"],
        "has_ground_truth": ds["has_ground_truth"],
        "example_input": ds["example_input"],
        "example_output": ds["example_output"],
    }


def _match_keywords(task: str) -> list[dict]:
    task_lower = task.lower()
    results = []
    for ds in DATASETS:
        hits = sum(1 for kw in ds["keywords"] if kw in task_lower)
        if hits == 0:
            continue
        results.append(_match_response(ds, hits))
    results.sort(key=lambda m: -m["confidence"])
    return results


@router.get("/datasets/match")
async def match_datasets_get(task: str = Query(..., min_length=4)) -> dict:
    """Legacy GET — frontend uses POST. Kept for backward compat."""
    return {"matches": _match_keywords(task)}


class DatasetMatchBody(BaseModel):
    task_description: str = Field(..., min_length=4)


@router.post("/datasets/match")
async def match_datasets_post(body: DatasetMatchBody = Body(...)) -> dict:
    """Wizard step 2: match task description against known datasets."""
    return {"matches": _match_keywords(body.task_description)}
