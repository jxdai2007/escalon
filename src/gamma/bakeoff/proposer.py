from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from gamma.api.models import Rubric, RubricCriterion
from gamma.eval.openrouter_client import OpenRouterClient
from gamma.eval.rubric import RUBRIC_PRESET_6DIM
from gamma.bakeoff.config import BakeoffTask


def _build_proposer_prompt(file_blocks: list[tuple[str, str]], max_tasks: int) -> str:
    lines = []
    for path, content in file_blocks:
        lines.append(f"--- {path} ---\n{content[:4000]}")
    blocks = "\n\n".join(lines)
    return (
        f"You are reading a codebase and proposing {max_tasks} concrete tasks an AI agent might be "
        "asked to do against it. Tasks should reflect realistic engineering work: refactors, bug fixes, "
        "test writing, doc generation, feature additions, code explanations.\n"
        "\nFor each task provide:\n"
        "- title (≤60 chars, action-oriented)\n"
        "- task_type (one of: refactor, bugfix, test_writing, docgen, feature, explain)\n"
        "- input (the prompt the agent sees, including relevant code snippets inline)\n"
        "- ideal_output (your best-guess correct output for grading; mark as LLM-generated)\n"
        "- source_files (list of file paths from the codebase this task touches)\n"
        f"\nReturn JSON: {{\"tasks\": [{{...}}, ...]}}. Up to {max_tasks} tasks. No prose outside JSON.\n"
        f"\nCodebase:\n{blocks}"
    )


def _parse_tasks_response(content: str) -> list[dict]:
    try:
        obj = json.loads(content)
        return obj.get("tasks", [])
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", content)
        if match:
            try:
                return json.loads(match.group(0)).get("tasks", [])
            except json.JSONDecodeError:
                return []
        return []


def _make_rubric_for_task(task_type: str) -> Rubric:
    return RUBRIC_PRESET_6DIM


async def propose_tasks(
    *,
    files: list[Path],
    repo_root: Path,
    client: OpenRouterClient,
    max_tasks: int = 30,
    model: str = "anthropic/claude-haiku-4.5",
) -> list[BakeoffTask]:
    blocks = []
    for f in files:
        try:
            content = f.read_text(errors="ignore")
        except OSError:
            continue
        blocks.append((str(f.relative_to(repo_root)), content))

    if not blocks:
        return []

    chat = await client.chat(
        model=model,
        messages=[{"role": "user", "content": _build_proposer_prompt(blocks, max_tasks)}],
        max_tokens=4096, temperature=0.2,
    )
    raw_tasks = _parse_tasks_response(chat.content)[:max_tasks]

    tasks: list[BakeoffTask] = []
    for raw in raw_tasks:
        try:
            task = BakeoffTask(
                id=f"task-{uuid.uuid4().hex[:10]}",
                title=raw.get("title", "untitled")[:60],
                task_type=raw.get("task_type", "refactor"),
                input=raw.get("input", ""),
                ideal_output=raw.get("ideal_output"),
                ideal_output_source="llm",
                rubric=_make_rubric_for_task(raw.get("task_type", "refactor")),
                source_files=raw.get("source_files", []),
            )
            tasks.append(task)
        except Exception:
            continue
    return tasks
