"""Seed eval batches for the 3 reference agents from HuggingFace.

Datasets per DESIGN §8:
  - NYer cartoon captions (HF: yguooo/newyorker_caption_ranking)
  - HumanEval (HF: openai_humaneval)
  - HotpotQA distractor split (HF: hotpot_qa)

We sample N=20 from each (DESIGN §11). Deterministic via fixed seed. Idempotent:
skips files already on disk unless --force.

Usage:
    python scripts/download_data.py --dataset humor --n 20
    python scripts/download_data.py --dataset coder --n 20
    python scripts/download_data.py --dataset rag --n 20
    python scripts/download_data.py --all
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Callable

from datasets import load_dataset  # type: ignore[import-not-found]

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

SEED = 2026

OUT_FILES = {
    "humor": DATA_DIR / "humor_eval.json",
    "coder": DATA_DIR / "coder_eval.json",
    "rag": DATA_DIR / "rag_eval.json",
}


def _sample(items: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    rng = random.Random(SEED)
    if len(items) <= n:
        return list(items)
    return rng.sample(items, n)


def _write_json(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)


# --- Per-dataset loaders ---

def load_humor(n: int) -> list[dict[str, Any]]:
    # yguooo/newyorker_caption_ranking has 3 configs:
    #   2_gpt4o_description — scene descriptions (what we want for captioning)
    #   1_rating             — human ratings (used later as anchor in tournament)
    #   3_cartoons           — base cartoon metadata
    # Try description config first; it provides the prompt the agent captions on.
    candidates = [
        ("yguooo/newyorker_caption_ranking", "2_gpt4o_description", "train"),
        ("yguooo/newyorker_caption_ranking", "3_cartoons", "train"),
        ("yguooo/newyorker_caption_ranking", "1_rating", "train"),
    ]
    errs: list[str] = []
    for repo, cfg, split in candidates:
        try:
            ds = load_dataset(repo, cfg, split=split)
            items = [dict(x) for x in ds.select(range(min(len(ds), 2000)))]
            # Attach the config so downstream code knows the schema.
            for it in items:
                it["_source_config"] = cfg
            return _sample(items, n)
        except Exception as e:  # noqa: BLE001
            errs.append(f"{repo}({cfg}): {type(e).__name__}: {str(e)[:120]}")
    raise RuntimeError("could not load NYer captioner dataset:\n  " + "\n  ".join(errs))


def load_coder(n: int) -> list[dict[str, Any]]:
    ds = load_dataset("openai_humaneval", split="test")
    items = [dict(x) for x in ds]
    return _sample(items, n)


def load_rag(n: int) -> list[dict[str, Any]]:
    # Distractor split = question + context paragraphs (some distractor) + answer.
    ds = load_dataset("hotpot_qa", "distractor", split="validation")
    # Keep only the fields we need — context can be huge.
    items: list[dict[str, Any]] = []
    for x in ds.select(range(min(len(ds), 500))):
        items.append({
            "id": x["id"],
            "question": x["question"],
            "answer": x["answer"],
            "type": x.get("type", ""),
            "level": x.get("level", ""),
            "context_titles": x["context"]["title"],
            "context_sentences": x["context"]["sentences"],
            "supporting_facts": x["supporting_facts"],
        })
    return _sample(items, n)


LOADERS: dict[str, Callable[[int], list[dict[str, Any]]]] = {
    "humor": load_humor,
    "coder": load_coder,
    "rag": load_rag,
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="re-download even if file present")
    ap.add_argument("--n", type=int, default=20, help="samples per dataset (DESIGN §11 default 20)")
    ap.add_argument("--dataset", choices=list(LOADERS.keys()), help="fetch only one dataset")
    ap.add_argument("--only", choices=list(LOADERS.keys()), help="alias for --dataset")
    ap.add_argument("--all", action="store_true", help="fetch all datasets")
    args = ap.parse_args()

    if args.all:
        targets = list(LOADERS.keys())
    elif args.dataset:
        targets = [args.dataset]
    elif args.only:
        targets = [args.only]
    else:
        ap.error("--dataset, --only, or --all required")
        return 1

    for key in targets:
        out = OUT_FILES[key]
        if out.exists() and not args.force:
            print(f"[skip] {key}: {out} already present ({out.stat().st_size} bytes)")
            continue
        print(f"[fetch] {key} → {out}")
        try:
            rows = LOADERS[key](args.n)
        except Exception as e:  # noqa: BLE001
            print(f"WARN: {key} download failed: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        _write_json(out, rows)
        preview = rows[0] if rows else {}
        preview_keys = list(preview.keys())[:8]
        print(f"  wrote {len(rows)} rows, keys: {preview_keys}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
