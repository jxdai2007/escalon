from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from escalon.api.models import Rubric, RubricCriterion
from escalon.eval.openrouter_client import OpenRouterClient
from escalon.eval.rubric import RUBRIC_PRESET_6DIM
from escalon.bakeoff.config import BakeoffTask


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
        "- input (≤800 chars; the prompt the agent sees, with relevant code snippet inline)\n"
        "- ideal_output (≤600 chars; your best-guess correct output for grading)\n"
        "- source_files (list of file paths from the codebase this task touches)\n"
        "\nKeep input and ideal_output COMPACT to fit response budget. Trim verbose code; "
        "use ellipses where appropriate.\n"
        f"\nReturn JSON: {{\"tasks\": [{{...}}, ...]}}. Up to {max_tasks} tasks. No prose outside JSON.\n"
        f"\nCodebase:\n{blocks}"
    )


def _salvage_complete_tasks(content: str) -> list[dict]:
    """Extract complete task objects when the JSON wrapper is truncated.
    Walks the raw response, finding balanced { ... } blocks that look like task objects.
    """
    results = []
    depth = 0
    start = -1
    in_str = False
    escape = False
    for i, ch in enumerate(content):
        if escape:
            escape = False
            continue
        if ch == "\\":
            escape = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                snippet = content[start:i + 1]
                try:
                    obj = json.loads(snippet)
                    if isinstance(obj, dict) and "title" in obj and "task_type" in obj:
                        results.append(obj)
                except json.JSONDecodeError:
                    pass
                start = -1
    return results


def _parse_tasks_response(content: str) -> list[dict]:
    # Strip markdown code fences if present.
    cleaned = re.sub(r"^\s*```(?:json)?\s*", "", content)
    cleaned = re.sub(r"\s*```\s*$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        return obj.get("tasks", [])
    except json.JSONDecodeError:
        # Try greedy match
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                return json.loads(match.group(0)).get("tasks", [])
            except json.JSONDecodeError:
                pass
        # Salvage individual task objects (handles truncated responses)
        return _salvage_complete_tasks(cleaned)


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
        max_tokens=8192, temperature=0.2,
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
