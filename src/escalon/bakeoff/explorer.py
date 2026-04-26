from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from escalon.eval.openrouter_client import OpenRouterClient


CODE_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".cpp", ".c", ".rb", ".swift", ".kt"}
SKIP_DIRS = {"node_modules", ".git", "dist", "build", "__pycache__", ".venv", "venv", ".pytest_cache", "vendor", ".next"}
MIN_BYTES = 5_000
MAX_BYTES = 100_000


@dataclass
class ClonedRepo:
    path: Path
    cleanup: callable


def clone_repo(url: str, *, depth: int = 1, timeout_s: int = 30) -> ClonedRepo:
    tmp = Path(tempfile.mkdtemp(prefix="escalon-bakeoff-"))
    try:
        subprocess.run(
            ["git", "clone", "--depth", str(depth), url, str(tmp)],
            check=True, timeout=timeout_s, capture_output=True,
        )
    except subprocess.CalledProcessError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"git clone failed: {e.stderr.decode()[:200]}")
    except subprocess.TimeoutExpired:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"git clone timed out after {timeout_s}s")

    def _cleanup():
        shutil.rmtree(tmp, ignore_errors=True)

    return ClonedRepo(path=tmp, cleanup=_cleanup)


def heuristic_shortlist(repo_root: Path, *, max_files: int = 50) -> list[Path]:
    candidates: list[tuple[int, Path]] = []
    for p in repo_root.rglob("*"):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix not in CODE_EXTENSIONS:
            continue
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size < MIN_BYTES or size > MAX_BYTES:
            continue
        score = 0
        rel = p.relative_to(repo_root)
        if rel.parts and rel.parts[0] in {"src", "lib", "app"}:
            score += 100
        if len(rel.parts) <= 2:
            score += 50
        candidates.append((score, p))
    candidates.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in candidates[:max_files]]


async def pick_files_via_llm(
    files: list[Path],
    *,
    repo_root: Path,
    client: OpenRouterClient,
    k: int = 10,
    model: str = "anthropic/claude-haiku-4.5",
) -> list[Path]:
    rels = [str(f.relative_to(repo_root)) for f in files]
    prompt = (
        f"Pick {k} files from this list that best represent the codebase's primary "
        "responsibilities. Prefer entry points, core modules, and files that show the "
        "project's domain (not test scaffolding or generated code).\n\n"
        f"Files:\n" + "\n".join(rels) + "\n\n"
        'Return JSON: {"files": ["path1", "path2", ...]}. No prose outside JSON.'
    )
    chat = await client.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=512, temperature=0.0,
    )
    try:
        obj = json.loads(chat.content)
        picked_rels = obj["files"]
    except (json.JSONDecodeError, KeyError):
        match = re.search(r"\{[^{}]*\}", chat.content)
        if match:
            obj = json.loads(match.group(0))
            picked_rels = obj["files"]
        else:
            return files[:k]

    by_rel = {str(f.relative_to(repo_root)): f for f in files}
    return [by_rel[r] for r in picked_rels if r in by_rel][:k]


async def explore_repo(
    *,
    repo_url: str | None = None,
    repo_path: Path | None = None,
    client: OpenRouterClient,
    k: int = 10,
) -> tuple[list[Path], ClonedRepo | None]:
    if repo_url:
        cloned = clone_repo(repo_url)
        root = cloned.path
    elif repo_path:
        cloned = None
        root = Path(repo_path)
    else:
        raise ValueError("repo_url or repo_path required")

    candidates = heuristic_shortlist(root, max_files=50)
    if not candidates:
        return [], cloned
    picked = await pick_files_via_llm(candidates, repo_root=root, client=client, k=k)
    return picked, cloned
