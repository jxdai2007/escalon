from __future__ import annotations

import json
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException

from escalon.bakeoff.config import (
    Bakeoff, BakeoffTask, BakeoffCreateRequest,
)
from escalon.bakeoff.explorer import explore_repo
from escalon.bakeoff.intent_expander import expand_intent_to_tasks
from escalon.bakeoff.proposer import propose_tasks
from escalon.bakeoff.storage import BakeoffStorage
from escalon.eval.openrouter_client import OpenRouterClient
from pydantic import BaseModel
from escalon.bakeoff.runner import run_bakeoff, OpenRouterExecutor
from escalon.eval.factory import build_evaluator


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


async def _expand_intent_in_background(
    bakeoff_id: str, description: str, values_text: str | None, max_tasks: int,
) -> None:
    """Background task: expand intent → tasks via LLM, persist, mark ready."""
    storage = get_storage()
    try:
        client = OpenRouterClient()
        tasks = await expand_intent_to_tasks(
            description=description,
            values_text=values_text,
            n=max_tasks,
            client=client,
        )
        storage.insert_tasks(bakeoff_id, tasks)
        storage.update_bakeoff_status(bakeoff_id, status="ready")
    except Exception as e:  # noqa: BLE001
        storage.update_bakeoff_status(bakeoff_id, status="error", error=str(e)[:500])


@router.post("", status_code=201)
async def create_bakeoff(req: BakeoffCreateRequest, background_tasks: BackgroundTasks):
    """POST /api/bakeoffs — create a bake-off from one of three sources.

    Spec §4.12. Validation of source-specific fields happens in
    BakeoffCreateRequest.model_validator (see config.py).
    """
    storage = get_storage()
    bakeoff_id = f"bakeoff-{uuid.uuid4().hex[:12]}"

    if req.source == "codebase":
        bakeoff = Bakeoff(
            id=bakeoff_id, repo_url=req.repo_url, repo_path=req.repo_path,
            models=req.models, evaluator=req.evaluator, status="proposing",
        )
        storage.insert_bakeoff(bakeoff)
        background_tasks.add_task(
            _propose_in_background, bakeoff_id, req.repo_url, req.repo_path, req.max_tasks,
        )
        return {"id": bakeoff_id, "status": "proposing"}

    if req.source == "task_list":
        # User supplied tasks directly. Persist and mark ready synchronously.
        bakeoff = Bakeoff(
            id=bakeoff_id, repo_url=None, repo_path=None,
            models=req.models, evaluator=req.evaluator, status="ready",
        )
        storage.insert_bakeoff(bakeoff)
        storage.insert_tasks(bakeoff_id, req.tasks or [])
        return {"id": bakeoff_id, "status": "ready"}

    if req.source == "intent":
        bakeoff = Bakeoff(
            id=bakeoff_id, repo_url=None, repo_path=None,
            models=req.models, evaluator=req.evaluator, status="proposing",
        )
        storage.insert_bakeoff(bakeoff)
        background_tasks.add_task(
            _expand_intent_in_background, bakeoff_id,
            req.description or "", req.values_text, req.max_tasks,
        )
        return {"id": bakeoff_id, "status": "proposing"}

    if req.source == "agent_spec":
        spec = json.loads(req.spec_json_content)  # already validated
        task_description = spec.get("task_description", "")
        # Only task_description flows to intent_expander. Blocks/model params are not
        # used at bakeoff creation time — they are part of the spec the user exports
        # for loop optimization (T2.1). Compare bakeoff tasks are LLM-proposed.
        bakeoff = Bakeoff(
            id=bakeoff_id, repo_url=None, repo_path=None,
            models=req.models, evaluator=req.evaluator, status="proposing",
        )
        storage.insert_bakeoff(bakeoff)
        background_tasks.add_task(
            _expand_intent_in_background, bakeoff_id,
            task_description, None, req.max_tasks,
        )
        return {"id": bakeoff_id, "status": "proposing"}

    # Should be unreachable — validator constrains source to the literal union.
    raise HTTPException(status_code=400, detail=f"unknown source: {req.source}")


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


class TaskUpdate(BaseModel):
    id: str
    accepted: bool | None = None
    ideal_output: str | None = None


class TasksPatch(BaseModel):
    tasks: list[TaskUpdate]


@router.patch("/{bakeoff_id}/tasks")
async def patch_tasks(bakeoff_id: str, body: TasksPatch):
    storage = get_storage()
    if storage.get_bakeoff(bakeoff_id) is None:
        raise HTTPException(404, "bakeoff not found")
    for t in body.tasks:
        storage.update_task(
            t.id,
            accepted=t.accepted,
            ideal_output=t.ideal_output,
            ideal_output_source="user" if t.ideal_output is not None else None,
        )
    return {"ok": True}


@router.post("/{bakeoff_id}/run", status_code=202)
async def run_bakeoff_endpoint(bakeoff_id: str, background_tasks: BackgroundTasks):
    storage = get_storage()
    bakeoff = storage.get_bakeoff(bakeoff_id)
    if bakeoff is None:
        raise HTTPException(404, "bakeoff not found")
    if bakeoff.status not in {"ready", "halted", "error"}:
        raise HTTPException(400, f"bakeoff in status {bakeoff.status} cannot run")

    accepted_tasks = [t for t in bakeoff.tasks if t.accepted]
    # judge is routed via escalon.eval.client.LLMClient — use openrouter/ prefix so calls go through OpenRouter (cheap_models, single API key) rather than native Anthropic which would require ANTHROPIC_API_KEY.
    pipeline_models = {"executor": "_", "judge": "openrouter/anthropic/claude-haiku-4.5", "mutator": "_"}
    evaluator = build_evaluator(bakeoff.evaluator, models=pipeline_models)
    executor = OpenRouterExecutor()

    async def _run():
        await run_bakeoff(
            bakeoff_id=bakeoff_id,
            models=bakeoff.models,
            tasks=accepted_tasks,
            executor=executor,
            evaluator=evaluator,
            storage=storage,
        )

    background_tasks.add_task(_run)
    return {"id": bakeoff_id, "status": "running"}


@router.get("/{bakeoff_id}/matrix")
async def get_matrix(bakeoff_id: str):
    storage = get_storage()
    if storage.get_bakeoff(bakeoff_id) is None:
        raise HTTPException(404, "bakeoff not found")
    results = storage.get_matrix(bakeoff_id)
    return {"results": [r.model_dump() for r in results]}


@router.get("/{bakeoff_id}/cell")
async def get_cell(bakeoff_id: str, task_id: str, model: str):
    storage = get_storage()
    cell = storage.get_cell(bakeoff_id, task_id, model)
    if cell is None:
        raise HTTPException(404, "cell not found")
    return cell.model_dump()


@router.post("/{bakeoff_id}/halt", status_code=202)
async def halt_bakeoff(bakeoff_id: str):
    storage = get_storage()
    if storage.get_bakeoff(bakeoff_id) is None:
        raise HTTPException(404, "bakeoff not found")
    storage.update_bakeoff_status(bakeoff_id, status="halted")
    return {"id": bakeoff_id, "status": "halted"}
