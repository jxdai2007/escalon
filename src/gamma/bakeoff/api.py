from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException

from gamma.bakeoff.config import (
    Bakeoff, BakeoffTask, BakeoffCreateRequest,
)
from gamma.bakeoff.explorer import explore_repo
from gamma.bakeoff.proposer import propose_tasks
from gamma.bakeoff.storage import BakeoffStorage
from gamma.eval.openrouter_client import OpenRouterClient


router = APIRouter(prefix="/api/bakeoffs", tags=["bakeoffs"])


_STORAGE: BakeoffStorage | None = None


def get_storage() -> BakeoffStorage:
    global _STORAGE
    if _STORAGE is None:
        path = Path("data/bakeoff.db")
        path.parent.mkdir(parents=True, exist_ok=True)
        _STORAGE = BakeoffStorage(path)
        _STORAGE.init_schema()
    return _STORAGE


async def _propose_in_background(bakeoff_id: str, repo_url: str | None, repo_path: str | None, max_tasks: int) -> None:
    storage = get_storage()
    try:
        client = OpenRouterClient()
        files, cloned = await explore_repo(
            repo_url=repo_url,
            repo_path=Path(repo_path) if repo_path else None,
            client=client,
        )
        repo_root = cloned.path if cloned else (Path(repo_path) if repo_path else Path("."))
        try:
            tasks = await propose_tasks(
                files=files,
                repo_root=repo_root,
                client=client,
                max_tasks=max_tasks,
            )
        finally:
            if cloned:
                cloned.cleanup()
        storage.insert_tasks(bakeoff_id, tasks)
        storage.update_bakeoff_status(bakeoff_id, status="ready")
    except Exception as e:
        storage.update_bakeoff_status(bakeoff_id, status="error", error=str(e)[:500])


@router.post("", status_code=201)
async def create_bakeoff(req: BakeoffCreateRequest, background_tasks: BackgroundTasks):
    if not req.repo_url and not req.repo_path:
        raise HTTPException(status_code=400, detail="repo_url or repo_path required")

    storage = get_storage()
    bakeoff_id = f"bakeoff-{uuid.uuid4().hex[:12]}"
    bakeoff = Bakeoff(
        id=bakeoff_id, repo_url=req.repo_url, repo_path=req.repo_path,
        models=req.models, evaluator=req.evaluator, status="proposing",
    )
    storage.insert_bakeoff(bakeoff)

    background_tasks.add_task(
        _propose_in_background, bakeoff_id, req.repo_url, req.repo_path, req.max_tasks,
    )

    return {"id": bakeoff_id, "status": "proposing"}


@router.get("/{bakeoff_id}")
async def get_bakeoff(bakeoff_id: str):
    storage = get_storage()
    b = storage.get_bakeoff(bakeoff_id)
    if b is None:
        raise HTTPException(status_code=404, detail="bakeoff not found")
    return b.model_dump()


@router.get("")
async def list_bakeoffs(limit: int = 50, offset: int = 0):
    storage = get_storage()
    items = storage.list_bakeoffs(limit=limit, offset=offset)
    return {"bakeoffs": [b.model_dump() for b in items]}
