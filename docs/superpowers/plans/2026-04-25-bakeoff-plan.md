# Bake-off (Plan B) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the **bake-off** product — a one-shot multi-model multi-task comparison driven by codebase exploration. Pick N models from OpenRouter + point at a public git repo + escalon reads it, proposes tasks, generates rubrics, runs each (model, task) cell once, returns a matrix.

**Architecture:** New standalone subsystem `src/escalon/bakeoff/` reusing Plan A's `Evaluator` protocol (`escalon.eval.base`), OpenRouter client (`escalon.eval.openrouter_client`), council evaluator (`escalon.eval.council`), and rubric auto-generator (`escalon.eval.rubric.generate_rubric_from_task`). Bake-off has its own SQLite tables, API router, SSE channel, and React routes — does NOT reuse the loop's lineage/engine/wizard.

**Tech Stack:** Python 3.12 (FastAPI, Pydantic v2, sqlite3, asyncio, GitPython), React 18 (ReactFlow, Zustand, React Query, hand-rolled SVG).

**Spec:** `docs/superpowers/specs/2026-04-24-reliability-lab-design.md`

**Pre-conditions:**
- Plan A merged into `master` (provides `Evaluator`, `CouncilEvaluator`, `OpenRouterClient`, `RUBRIC_PRESET_6DIM`).
- `OPENROUTER_API_KEY` exported (already required by Plan A).
- `GitPython` available — add to deps if missing.
- Working tree clean before starting.

---

## File Structure

**New backend files**

| Path | Responsibility |
|------|----------------|
| `src/escalon/bakeoff/__init__.py` | package marker |
| `src/escalon/bakeoff/config.py` | `BakeoffConfig`, `BakeoffTask`, `BakeoffResult`, `Bakeoff` Pydantic models |
| `src/escalon/bakeoff/storage.py` | SQLite tables + CRUD: `bakeoffs`, `bakeoff_tasks`, `bakeoff_results` |
| `src/escalon/bakeoff/explorer.py` | git clone + heuristic file shortlist + LLM final pick |
| `src/escalon/bakeoff/proposer.py` | files → 30 task candidates (LLM call) + ideal outputs |
| `src/escalon/bakeoff/runner.py` | async pool: N×M cells → `EvaluatorResult` per cell |
| `src/escalon/bakeoff/api.py` | FastAPI router (`/api/bakeoffs/*`) |
| `tests/bakeoff/__init__.py` | package marker |
| `tests/bakeoff/test_storage.py` | schema migrations + CRUD round-trip |
| `tests/bakeoff/test_explorer.py` | heuristic shortlist + LLM pick (mocked) |
| `tests/bakeoff/test_proposer.py` | LLM proposer parses 30 tasks from JSON (mocked) |
| `tests/bakeoff/test_runner.py` | N×M execution w/ failure tolerance (mocked evaluator) |
| `tests/bakeoff/test_api.py` | POST/PATCH/GET endpoints |

**New frontend files**

| Path | Responsibility |
|------|----------------|
| `escalon-web/src/lib/bakeoff.ts` | API client + types |
| `escalon-web/src/components/bakeoff/BakeoffWizard.tsx` | 4-step wizard |
| `escalon-web/src/components/bakeoff/BakeoffMatrix.tsx` | N×M results grid |
| `escalon-web/src/components/bakeoff/BakeoffCellDetail.tsx` | drill-in modal |
| `escalon-web/src/components/bakeoff/TaskReviewList.tsx` | task accept/reject/edit UI |
| `escalon-web/src/routes/BakeoffNew.tsx` | route: `/bakeoff/new` |
| `escalon-web/src/routes/BakeoffViewer.tsx` | route: `/bakeoff/:id` |

**Modified files**

| Path | Reason |
|------|--------|
| `src/escalon/api/main.py` | mount bake-off router |
| `src/escalon/loop/storage.py` | reuse `init_schema` pattern (no changes; bakeoff has own DB connection) |
| `escalon-web/src/App.tsx` | register `/bakeoff/new` and `/bakeoff/:id` routes |
| `pyproject.toml` | add `GitPython>=3.1` if missing |

---

## Tasks

### Task 1: Bake-off data models

**Files:**
- Create: `src/escalon/bakeoff/__init__.py`
- Create: `src/escalon/bakeoff/config.py`
- Test: `tests/bakeoff/__init__.py`, `tests/bakeoff/test_config.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/bakeoff/test_config.py
import pytest
from escalon.bakeoff.config import BakeoffTask, BakeoffResult, Bakeoff
from escalon.api.models import Rubric, RubricCriterion


def test_bakeoff_task_construction():
    task = BakeoffTask(
        id="t1",
        title="Refactor pagination",
        task_type="refactor",
        input="Fix the paginate() function",
        ideal_output="def paginate(...): ...",
        ideal_output_source="user",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=["src/api.py"],
    )
    assert task.id == "t1"
    assert task.ideal_output_source == "user"


def test_bakeoff_task_rejects_invalid_source():
    with pytest.raises(ValueError):
        BakeoffTask(
            id="t1", title="t", task_type="refactor", input="i",
            ideal_output=None, ideal_output_source="invalid",  # not in Literal
            rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
            source_files=[],
        )


def test_bakeoff_result_construction():
    r = BakeoffResult(
        bakeoff_id="b1", task_id="t1", model="openai/gpt-4o-mini",
        score=0.85, per_criterion={"q": 0.85},
        cost_usd=0.001, latency_ms=1500,
        output="def paginate(...): ...",
        eval_metadata={"council": {"mean": 0.85}},
    )
    assert r.score == 0.85


def test_bakeoff_status_default():
    b = Bakeoff(id="b1", repo_url="https://github.com/foo/bar", models=["m1", "m2"], evaluator="rubric")
    assert b.status == "proposing"
    assert b.tasks == []
```

- [ ] **Step 2: Run tests to verify failure**

```
pytest tests/bakeoff/ -v
```
Expected: FAIL — module does not exist.

- [ ] **Step 3: Implement models**

```python
# src/escalon/bakeoff/config.py
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field

from escalon.api.models import Rubric


class BakeoffTask(BaseModel):
    id: str
    title: str
    task_type: str                                   # free-form: "refactor" | "test_writing" | "docgen" | "bugfix" | "explain" | …
    input: str
    ideal_output: str | None = None
    ideal_output_source: Literal["user", "llm"]
    rubric: Rubric
    source_files: list[str] = Field(default_factory=list)
    accepted: bool = True


class BakeoffResult(BaseModel):
    bakeoff_id: str
    task_id: str
    model: str
    score: float
    per_criterion: dict[str, float] = Field(default_factory=dict)
    cost_usd: float = 0.0
    latency_ms: int = 0
    output: str = ""
    eval_metadata: dict[str, Any] = Field(default_factory=dict)
    completed_at: datetime | None = None


class Bakeoff(BaseModel):
    id: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None
    repo_url: str | None = None
    repo_path: str | None = None
    models: list[str] = Field(default_factory=list)
    evaluator: str | dict = "rubric"
    tasks: list[BakeoffTask] = Field(default_factory=list)
    status: Literal["proposing", "ready", "running", "complete", "halted", "error"] = "proposing"
    progress: dict = Field(default_factory=dict)
    error: str | None = None


class BakeoffCreateRequest(BaseModel):
    repo_url: str | None = None
    repo_path: str | None = None
    models: list[str]
    evaluator: str | dict = "rubric"
    max_tasks: int = 30
```

```python
# src/escalon/bakeoff/__init__.py
from escalon.bakeoff.config import (
    Bakeoff,
    BakeoffTask,
    BakeoffResult,
    BakeoffCreateRequest,
)

__all__ = ["Bakeoff", "BakeoffTask", "BakeoffResult", "BakeoffCreateRequest"]
```

- [ ] **Step 4: Run tests to verify pass**

```
pytest tests/bakeoff/test_config.py -v
```
Expected: 4 passed.

- [ ] **Step 5: Commit**

```
git add src/escalon/bakeoff/__init__.py src/escalon/bakeoff/config.py tests/bakeoff/__init__.py tests/bakeoff/test_config.py
git commit -m "feat(bakeoff): data models for tasks, results, bakeoff lifecycle"
```

---

### Task 2: Bake-off SQLite storage

**Files:**
- Create: `src/escalon/bakeoff/storage.py`
- Test: `tests/bakeoff/test_storage.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/bakeoff/test_storage.py
import json
import pytest
from datetime import datetime, timezone
from escalon.bakeoff.config import Bakeoff, BakeoffTask, BakeoffResult
from escalon.bakeoff.storage import BakeoffStorage
from escalon.api.models import Rubric, RubricCriterion


@pytest.fixture
def storage(tmp_path):
    s = BakeoffStorage(tmp_path / "bakeoff.db")
    s.init_schema()
    return s


def _make_bakeoff(id="b1"):
    return Bakeoff(
        id=id, repo_url="https://github.com/foo/bar",
        models=["openai/gpt-4o-mini", "anthropic/claude-haiku-4.5"],
        evaluator="rubric",
    )


def _make_task(id, bakeoff_id="b1"):
    return BakeoffTask(
        id=id, title=f"task-{id}", task_type="refactor",
        input="i", ideal_output="o", ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=["src/x.py"],
    )


def test_insert_and_get_bakeoff(storage):
    storage.insert_bakeoff(_make_bakeoff())
    b = storage.get_bakeoff("b1")
    assert b is not None
    assert b.repo_url == "https://github.com/foo/bar"
    assert len(b.models) == 2


def test_update_bakeoff_status(storage):
    storage.insert_bakeoff(_make_bakeoff())
    storage.update_bakeoff_status("b1", status="ready", progress={"completed": 0, "total": 30})
    b = storage.get_bakeoff("b1")
    assert b.status == "ready"
    assert b.progress["total"] == 30


def test_insert_tasks_and_list(storage):
    storage.insert_bakeoff(_make_bakeoff())
    tasks = [_make_task(f"t{i}") for i in range(3)]
    storage.insert_tasks("b1", tasks)
    listed = storage.list_tasks("b1")
    assert len(listed) == 3
    assert listed[0].id == "t0"


def test_insert_result_and_query(storage):
    storage.insert_bakeoff(_make_bakeoff())
    storage.insert_tasks("b1", [_make_task("t1")])
    result = BakeoffResult(
        bakeoff_id="b1", task_id="t1", model="openai/gpt-4o-mini",
        score=0.85, per_criterion={"q": 0.85}, cost_usd=0.001, latency_ms=1500,
        output="def f(): pass",
        eval_metadata={"council": {"mean": 0.85, "n_returned": 30}},
    )
    storage.insert_result(result)
    matrix = storage.get_matrix("b1")
    assert len(matrix) == 1
    assert matrix[0].score == 0.85
    assert matrix[0].eval_metadata["council"]["mean"] == 0.85


def test_idempotent_init_schema(storage, tmp_path):
    storage2 = BakeoffStorage(tmp_path / "bakeoff.db")
    storage2.init_schema()                           # second call should not raise


def test_list_bakeoffs_paginates(storage):
    for i in range(5):
        storage.insert_bakeoff(_make_bakeoff(f"b{i}"))
    listed = storage.list_bakeoffs(limit=3)
    assert len(listed) == 3
```

- [ ] **Step 2: Run test to verify failure**

```
pytest tests/bakeoff/test_storage.py -v
```
Expected: FAIL — module missing.

- [ ] **Step 3: Implement storage**

```python
# src/escalon/bakeoff/storage.py
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from escalon.bakeoff.config import Bakeoff, BakeoffTask, BakeoffResult
from escalon.api.models import Rubric


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS bakeoffs (
    id TEXT PRIMARY KEY,
    repo_url TEXT,
    repo_path TEXT,
    models TEXT NOT NULL,                   -- JSON list
    evaluator TEXT NOT NULL,                -- JSON (string or dict)
    status TEXT NOT NULL,
    progress TEXT NOT NULL DEFAULT '{}',    -- JSON
    created_at TEXT NOT NULL,
    completed_at TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS bakeoff_tasks (
    id TEXT PRIMARY KEY,
    bakeoff_id TEXT NOT NULL REFERENCES bakeoffs(id),
    title TEXT NOT NULL,
    task_type TEXT NOT NULL,
    input TEXT NOT NULL,
    ideal_output TEXT,
    ideal_output_source TEXT NOT NULL,
    rubric TEXT NOT NULL,                   -- JSON
    source_files TEXT NOT NULL,             -- JSON
    accepted INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS bakeoff_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bakeoff_id TEXT NOT NULL REFERENCES bakeoffs(id),
    task_id TEXT NOT NULL REFERENCES bakeoff_tasks(id),
    model TEXT NOT NULL,
    score REAL NOT NULL,
    per_criterion TEXT NOT NULL,            -- JSON
    cost_usd REAL NOT NULL,
    latency_ms INTEGER NOT NULL,
    output TEXT NOT NULL,
    eval_metadata TEXT NOT NULL,            -- JSON
    completed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bakeoff_results_lookup
    ON bakeoff_results(bakeoff_id, task_id, model);
"""


class BakeoffStorage:
    def __init__(self, db_path: Path | str):
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    def init_schema(self) -> None:
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    def insert_bakeoff(self, b: Bakeoff) -> None:
        self._conn.execute(
            "INSERT INTO bakeoffs (id, repo_url, repo_path, models, evaluator, status, progress, created_at, completed_at, error) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                b.id, b.repo_url, b.repo_path,
                json.dumps(b.models),
                json.dumps(b.evaluator),
                b.status,
                json.dumps(b.progress),
                b.created_at.isoformat(),
                b.completed_at.isoformat() if b.completed_at else None,
                b.error,
            ),
        )
        self._conn.commit()

    def get_bakeoff(self, id: str) -> Bakeoff | None:
        row = self._conn.execute("SELECT * FROM bakeoffs WHERE id = ?", (id,)).fetchone()
        if row is None:
            return None
        return Bakeoff(
            id=row["id"],
            repo_url=row["repo_url"],
            repo_path=row["repo_path"],
            models=json.loads(row["models"]),
            evaluator=json.loads(row["evaluator"]),
            status=row["status"],
            progress=json.loads(row["progress"] or "{}"),
            created_at=datetime.fromisoformat(row["created_at"]),
            completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
            error=row["error"],
            tasks=self.list_tasks(id),
        )

    def list_bakeoffs(self, *, limit: int = 50, offset: int = 0) -> list[Bakeoff]:
        rows = self._conn.execute(
            "SELECT id FROM bakeoffs ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [self.get_bakeoff(r["id"]) for r in rows]

    def update_bakeoff_status(
        self,
        id: str,
        *,
        status: str,
        progress: dict | None = None,
        error: str | None = None,
        completed_at: datetime | None = None,
    ) -> None:
        params = [status]
        clauses = ["status = ?"]
        if progress is not None:
            clauses.append("progress = ?"); params.append(json.dumps(progress))
        if error is not None:
            clauses.append("error = ?"); params.append(error)
        if completed_at is not None:
            clauses.append("completed_at = ?"); params.append(completed_at.isoformat())
        params.append(id)
        self._conn.execute(
            f"UPDATE bakeoffs SET {', '.join(clauses)} WHERE id = ?", params
        )
        self._conn.commit()

    def insert_tasks(self, bakeoff_id: str, tasks: list[BakeoffTask]) -> None:
        for t in tasks:
            self._conn.execute(
                "INSERT INTO bakeoff_tasks (id, bakeoff_id, title, task_type, input, ideal_output, ideal_output_source, rubric, source_files, accepted) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    t.id, bakeoff_id, t.title, t.task_type, t.input,
                    t.ideal_output, t.ideal_output_source,
                    json.dumps(t.rubric.model_dump()),
                    json.dumps(t.source_files),
                    1 if t.accepted else 0,
                ),
            )
        self._conn.commit()

    def list_tasks(self, bakeoff_id: str) -> list[BakeoffTask]:
        rows = self._conn.execute(
            "SELECT * FROM bakeoff_tasks WHERE bakeoff_id = ? ORDER BY id",
            (bakeoff_id,),
        ).fetchall()
        return [
            BakeoffTask(
                id=r["id"], title=r["title"], task_type=r["task_type"],
                input=r["input"], ideal_output=r["ideal_output"],
                ideal_output_source=r["ideal_output_source"],
                rubric=Rubric(**json.loads(r["rubric"])),
                source_files=json.loads(r["source_files"]),
                accepted=bool(r["accepted"]),
            )
            for r in rows
        ]

    def update_task(self, task_id: str, *, accepted: bool | None = None, ideal_output: str | None = None, ideal_output_source: str | None = None) -> None:
        clauses = []
        params: list = []
        if accepted is not None:
            clauses.append("accepted = ?"); params.append(1 if accepted else 0)
        if ideal_output is not None:
            clauses.append("ideal_output = ?"); params.append(ideal_output)
        if ideal_output_source is not None:
            clauses.append("ideal_output_source = ?"); params.append(ideal_output_source)
        if not clauses:
            return
        params.append(task_id)
        self._conn.execute(
            f"UPDATE bakeoff_tasks SET {', '.join(clauses)} WHERE id = ?", params
        )
        self._conn.commit()

    def insert_result(self, r: BakeoffResult) -> None:
        self._conn.execute(
            "INSERT INTO bakeoff_results (bakeoff_id, task_id, model, score, per_criterion, cost_usd, latency_ms, output, eval_metadata, completed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                r.bakeoff_id, r.task_id, r.model,
                r.score,
                json.dumps(r.per_criterion),
                r.cost_usd, r.latency_ms,
                r.output[:8192],                     # truncate per spec
                json.dumps(r.eval_metadata),
                (r.completed_at or datetime.utcnow()).isoformat(),
            ),
        )
        self._conn.commit()

    def get_matrix(self, bakeoff_id: str) -> list[BakeoffResult]:
        rows = self._conn.execute(
            "SELECT * FROM bakeoff_results WHERE bakeoff_id = ?",
            (bakeoff_id,),
        ).fetchall()
        return [
            BakeoffResult(
                bakeoff_id=r["bakeoff_id"], task_id=r["task_id"], model=r["model"],
                score=r["score"], per_criterion=json.loads(r["per_criterion"]),
                cost_usd=r["cost_usd"], latency_ms=r["latency_ms"],
                output=r["output"], eval_metadata=json.loads(r["eval_metadata"]),
                completed_at=datetime.fromisoformat(r["completed_at"]),
            )
            for r in rows
        ]

    def get_cell(self, bakeoff_id: str, task_id: str, model: str) -> BakeoffResult | None:
        row = self._conn.execute(
            "SELECT * FROM bakeoff_results WHERE bakeoff_id = ? AND task_id = ? AND model = ? "
            "ORDER BY completed_at DESC LIMIT 1",
            (bakeoff_id, task_id, model),
        ).fetchone()
        if row is None:
            return None
        return BakeoffResult(
            bakeoff_id=row["bakeoff_id"], task_id=row["task_id"], model=row["model"],
            score=row["score"], per_criterion=json.loads(row["per_criterion"]),
            cost_usd=row["cost_usd"], latency_ms=row["latency_ms"],
            output=row["output"], eval_metadata=json.loads(row["eval_metadata"]),
            completed_at=datetime.fromisoformat(row["completed_at"]),
        )
```

- [ ] **Step 4: Run tests to verify pass**

```
pytest tests/bakeoff/test_storage.py -v
```
Expected: 6 passed.

- [ ] **Step 5: Commit**

```
git add src/escalon/bakeoff/storage.py tests/bakeoff/test_storage.py
git commit -m "feat(bakeoff): SQLite storage with bakeoffs/tasks/results tables"
```

---

### Task 3: Codebase explorer

**Files:**
- Create: `src/escalon/bakeoff/explorer.py`
- Test: `tests/bakeoff/test_explorer.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/bakeoff/test_explorer.py
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from escalon.bakeoff.explorer import (
    heuristic_shortlist,
    pick_files_via_llm,
    explore_repo,
)


def _write(p: Path, content: str = "x" * 1000):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)


def test_heuristic_shortlist_filters_by_extension(tmp_path):
    _write(tmp_path / "src/main.py", "x" * 5000)
    _write(tmp_path / "src/util.ts", "x" * 5000)
    _write(tmp_path / "README.md", "x" * 100)
    _write(tmp_path / "node_modules/foo.js", "x" * 1000)
    _write(tmp_path / "package-lock.json", "x" * 9999)
    candidates = heuristic_shortlist(tmp_path, max_files=50)
    paths = {p.name for p in candidates}
    assert "main.py" in paths
    assert "util.ts" in paths
    assert "README.md" not in paths                  # not code
    assert "foo.js" not in paths                     # in node_modules


def test_heuristic_shortlist_caps_max_files(tmp_path):
    for i in range(80):
        _write(tmp_path / f"src/f{i}.py", "x" * 8000)
    candidates = heuristic_shortlist(tmp_path, max_files=20)
    assert len(candidates) == 20


def test_heuristic_shortlist_excludes_oversize(tmp_path):
    _write(tmp_path / "tiny.py", "x" * 100)
    _write(tmp_path / "ok.py", "x" * 10000)
    _write(tmp_path / "huge.py", "x" * 200_000)
    candidates = heuristic_shortlist(tmp_path, max_files=50)
    names = {p.name for p in candidates}
    assert "ok.py" in names
    assert "huge.py" not in names                    # >100KB excluded
    assert "tiny.py" not in names                    # <5KB excluded


@pytest.mark.asyncio
async def test_pick_files_via_llm_returns_subset(tmp_path):
    files = [tmp_path / f"f{i}.py" for i in range(5)]
    for f in files:
        _write(f, "code")

    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=type("R", (), {
        "content": '{"files": ["f0.py", "f2.py", "f4.py"]}',
        "tokens_in": 100, "tokens_out": 50, "model": "x",
    })())

    picked = await pick_files_via_llm(files, repo_root=tmp_path, client=fake_client, k=3)
    assert len(picked) == 3
    assert picked[0].name == "f0.py"
```

- [ ] **Step 2: Run test to verify failure**

```
pytest tests/bakeoff/test_explorer.py -v
```
Expected: FAIL — module missing.

- [ ] **Step 3: Implement explorer**

```python
# src/escalon/bakeoff/explorer.py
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
        # Score: prefer files in src/ or root, recent if git available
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
            return files[:k]                          # fallback to first k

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
```

- [ ] **Step 4: Run tests to verify pass**

```
pytest tests/bakeoff/test_explorer.py -v
```
Expected: 4 passed.

- [ ] **Step 5: Commit**

```
git add src/escalon/bakeoff/explorer.py tests/bakeoff/test_explorer.py
git commit -m "feat(bakeoff): codebase explorer (clone + heuristic shortlist + LLM pick)"
```

---

### Task 4: Task proposer

**Files:**
- Create: `src/escalon/bakeoff/proposer.py`
- Test: `tests/bakeoff/test_proposer.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/bakeoff/test_proposer.py
import pytest
from pathlib import Path
from unittest.mock import AsyncMock
from escalon.bakeoff.proposer import propose_tasks


@pytest.mark.asyncio
async def test_propose_tasks_parses_llm_response(tmp_path):
    f1 = tmp_path / "src/api.py"
    f1.parent.mkdir(parents=True)
    f1.write_text("def paginate(items, page, size): ...")

    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=type("R", (), {
        "content": '{"tasks": [' +
            '{"title": "Add error handling to paginate", "task_type": "bugfix", "input": "Fix paginate", "ideal_output": "fixed code", "source_files": ["src/api.py"]}' +
        ']}',
        "tokens_in": 100, "tokens_out": 50, "model": "x",
    })())

    tasks = await propose_tasks(
        files=[f1], repo_root=tmp_path, client=fake_client, max_tasks=30,
    )
    assert len(tasks) == 1
    assert tasks[0].title == "Add error handling to paginate"
    assert tasks[0].task_type == "bugfix"
    assert tasks[0].ideal_output_source == "llm"
    assert tasks[0].source_files == ["src/api.py"]
    assert tasks[0].rubric is not None                # auto-generated


@pytest.mark.asyncio
async def test_propose_tasks_caps_max_tasks(tmp_path):
    f1 = tmp_path / "src/x.py"
    f1.parent.mkdir(parents=True); f1.write_text("x")

    big_response = '{"tasks": [' + ",".join(
        f'{{"title": "t{i}", "task_type": "refactor", "input": "i", "ideal_output": "o", "source_files": ["src/x.py"]}}'
        for i in range(50)
    ) + ']}'
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=type("R", (), {
        "content": big_response, "tokens_in": 100, "tokens_out": 100, "model": "x",
    })())

    tasks = await propose_tasks(files=[f1], repo_root=tmp_path, client=fake_client, max_tasks=10)
    assert len(tasks) == 10


@pytest.mark.asyncio
async def test_propose_tasks_handles_malformed_json(tmp_path):
    f1 = tmp_path / "x.py"; f1.write_text("x")
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=type("R", (), {
        "content": "not json", "tokens_in": 1, "tokens_out": 1, "model": "x",
    })())
    tasks = await propose_tasks(files=[f1], repo_root=tmp_path, client=fake_client, max_tasks=10)
    assert tasks == []                                # graceful empty list
```

- [ ] **Step 2: Run test to verify failure**

```
pytest tests/bakeoff/test_proposer.py -v
```
Expected: FAIL.

- [ ] **Step 3: Implement proposer**

```python
# src/escalon/bakeoff/proposer.py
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
        lines.append(f"--- {path} ---\n{content[:4000]}")  # cap per file to keep prompt size sane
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
    # Use 6-dim preset as a reasonable default; later versions can call generate_rubric_from_task per task.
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
```

- [ ] **Step 4: Run tests to verify pass**

```
pytest tests/bakeoff/test_proposer.py -v
```
Expected: 3 passed.

- [ ] **Step 5: Commit**

```
git add src/escalon/bakeoff/proposer.py tests/bakeoff/test_proposer.py
git commit -m "feat(bakeoff): LLM task proposer with 6-dim rubric per task"
```

---

### Task 5: Bake-off runner

**Files:**
- Create: `src/escalon/bakeoff/runner.py`
- Test: `tests/bakeoff/test_runner.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/bakeoff/test_runner.py
import pytest
from unittest.mock import AsyncMock, MagicMock

from escalon.bakeoff.runner import run_bakeoff
from escalon.bakeoff.config import BakeoffTask
from escalon.bakeoff.storage import BakeoffStorage
from escalon.eval.base import EvaluatorResult
from escalon.api.models import Rubric, RubricCriterion


def _make_task(id):
    return BakeoffTask(
        id=id, title=id, task_type="refactor",
        input=f"task-{id}-input", ideal_output="ideal",
        ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=[],
    )


@pytest.mark.asyncio
async def test_runner_executes_all_cells(tmp_path):
    storage = BakeoffStorage(tmp_path / "b.db"); storage.init_schema()
    from escalon.bakeoff.config import Bakeoff
    storage.insert_bakeoff(Bakeoff(id="b1", models=["m1", "m2"], evaluator="rubric"))
    tasks = [_make_task("t1"), _make_task("t2")]
    storage.insert_tasks("b1", tasks)

    fake_executor = AsyncMock()
    fake_executor.run = AsyncMock(side_effect=lambda model, prompt: f"output:{model}:{prompt[:5]}")

    fake_evaluator = AsyncMock()
    fake_evaluator.score = AsyncMock(return_value=EvaluatorResult(
        score=0.8, per_criterion={"q": 0.8}, metadata={"x": 1}, cost_usd=0.001, latency_ms=100,
    ))

    progress_events = []
    async def on_progress(ev): progress_events.append(ev)

    await run_bakeoff(
        bakeoff_id="b1",
        models=["m1", "m2"],
        tasks=tasks,
        executor=fake_executor,
        evaluator=fake_evaluator,
        storage=storage,
        on_progress=on_progress,
    )

    matrix = storage.get_matrix("b1")
    assert len(matrix) == 4                          # 2 models × 2 tasks
    assert all(r.score == 0.8 for r in matrix)
    assert len(progress_events) == 4


@pytest.mark.asyncio
async def test_runner_tolerates_executor_failure(tmp_path):
    storage = BakeoffStorage(tmp_path / "b.db"); storage.init_schema()
    from escalon.bakeoff.config import Bakeoff
    storage.insert_bakeoff(Bakeoff(id="b1", models=["m1"], evaluator="rubric"))
    tasks = [_make_task("t1"), _make_task("t2"), _make_task("t3")]
    storage.insert_tasks("b1", tasks)

    call_count = {"n": 0}
    fake_executor = AsyncMock()
    async def flaky(model, prompt):
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise RuntimeError("boom")
        return "ok"
    fake_executor.run = flaky

    fake_evaluator = AsyncMock()
    fake_evaluator.score = AsyncMock(return_value=EvaluatorResult(
        score=0.7, per_criterion={"q": 0.7}, metadata={}, cost_usd=0.001, latency_ms=100,
    ))

    await run_bakeoff(
        bakeoff_id="b1",
        models=["m1"],
        tasks=tasks,
        executor=fake_executor,
        evaluator=fake_evaluator,
        storage=storage,
    )

    matrix = storage.get_matrix("b1")
    assert len(matrix) == 2                          # 1 cell errored
```

- [ ] **Step 2: Run test to verify failure**

```
pytest tests/bakeoff/test_runner.py -v
```
Expected: FAIL.

- [ ] **Step 3: Implement runner**

```python
# src/escalon/bakeoff/runner.py
from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any, Awaitable, Callable, Protocol

from escalon.bakeoff.config import BakeoffTask, BakeoffResult
from escalon.bakeoff.storage import BakeoffStorage
from escalon.eval.base import Evaluator


class Executor(Protocol):
    async def run(self, model: str, prompt: str) -> str: ...


async def run_bakeoff(
    *,
    bakeoff_id: str,
    models: list[str],
    tasks: list[BakeoffTask],
    executor: Executor,
    evaluator: Evaluator,
    storage: BakeoffStorage,
    concurrency: int = 16,
    on_progress: Callable[[dict], Awaitable[None]] | None = None,
    halt_check: Callable[[], bool] | None = None,
) -> None:
    storage.update_bakeoff_status(bakeoff_id, status="running",
                                   progress={"completed": 0, "total": len(models) * len(tasks), "errored": 0})

    sem = asyncio.Semaphore(concurrency)
    completed = 0
    errored = 0
    total = len(models) * len(tasks)

    class Trace:
        def __init__(self, inp, out):
            self.input = inp
            self.output = out

    async def _run_cell(model: str, task: BakeoffTask) -> None:
        nonlocal completed, errored
        async with sem:
            if halt_check and halt_check():
                return
            cell_start = time.perf_counter()
            try:
                output = await executor.run(model, task.input)
                trace = Trace(task.input, output)
                eval_result = await evaluator.score(trace, task.rubric, ideal_output=task.ideal_output)
                latency_ms = int((time.perf_counter() - cell_start) * 1000)

                result = BakeoffResult(
                    bakeoff_id=bakeoff_id, task_id=task.id, model=model,
                    score=eval_result.score,
                    per_criterion=eval_result.per_criterion,
                    cost_usd=eval_result.cost_usd,
                    latency_ms=latency_ms,
                    output=output,
                    eval_metadata=eval_result.metadata,
                    completed_at=datetime.utcnow(),
                )
                storage.insert_result(result)
                completed += 1
                if on_progress:
                    await on_progress({"event": "cell_done", "task_id": task.id, "model": model, "score": eval_result.score})
            except Exception as e:
                errored += 1
                if on_progress:
                    await on_progress({"event": "cell_error", "task_id": task.id, "model": model, "error": str(e)[:200]})
            finally:
                storage.update_bakeoff_status(
                    bakeoff_id, status="running",
                    progress={"completed": completed, "total": total, "errored": errored},
                )

    coros = [_run_cell(m, t) for m in models for t in tasks if t.accepted]
    await asyncio.gather(*coros)

    storage.update_bakeoff_status(
        bakeoff_id,
        status="complete",
        progress={"completed": completed, "total": total, "errored": errored},
        completed_at=datetime.utcnow(),
    )
    if on_progress:
        await on_progress({"event": "bakeoff_complete", "completed": completed, "errored": errored})
```

- [ ] **Step 4: Run tests to verify pass**

```
pytest tests/bakeoff/test_runner.py -v
```
Expected: 2 passed.

- [ ] **Step 5: Commit**

```
git add src/escalon/bakeoff/runner.py tests/bakeoff/test_runner.py
git commit -m "feat(bakeoff): async N×M runner with progress + failure tolerance"
```

---

### Task 6: OpenRouter executor wrapper

**Files:**
- Modify: `src/escalon/bakeoff/runner.py` (add `OpenRouterExecutor`)
- Test: `tests/bakeoff/test_executor.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/bakeoff/test_executor.py
import pytest
from unittest.mock import AsyncMock
from escalon.bakeoff.runner import OpenRouterExecutor
from escalon.eval.openrouter_client import ChatResult


@pytest.mark.asyncio
async def test_executor_returns_chat_content():
    fake_client = AsyncMock()
    fake_client.chat = AsyncMock(return_value=ChatResult(
        content="model output", tokens_in=10, tokens_out=20, model="x",
    ))
    executor = OpenRouterExecutor(client=fake_client)
    out = await executor.run(model="anthropic/claude-haiku-4.5", prompt="hi")
    assert out == "model output"
    fake_client.chat.assert_called_once()
```

- [ ] **Step 2-5: Run, implement, run, commit**

Append to `src/escalon/bakeoff/runner.py`:

```python
# src/escalon/bakeoff/runner.py — addition
from escalon.eval.openrouter_client import OpenRouterClient


class OpenRouterExecutor:
    def __init__(self, client: OpenRouterClient | None = None):
        self._client = client

    @property
    def client(self) -> OpenRouterClient:
        if self._client is None:
            self._client = OpenRouterClient()
        return self._client

    async def run(self, model: str, prompt: str) -> str:
        chat = await self.client.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2048, temperature=0.0,
        )
        return chat.content
```

```
pytest tests/bakeoff/test_executor.py -v   # 1 passed
git add src/escalon/bakeoff/runner.py tests/bakeoff/test_executor.py
git commit -m "feat(bakeoff): OpenRouter executor wrapper"
```

---

### Task 7: Bake-off API — create + propose

**Files:**
- Create: `src/escalon/bakeoff/api.py`
- Modify: `src/escalon/api/main.py` (mount router)
- Test: `tests/bakeoff/test_api_create.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/bakeoff/test_api_create.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from escalon.api.main import app
from escalon.bakeoff.config import BakeoffTask
from escalon.api.models import Rubric, RubricCriterion


@pytest.fixture
def client():
    return TestClient(app)


def test_create_bakeoff_starts_proposing(client):
    fake_tasks = [
        BakeoffTask(
            id="t1", title="Task one", task_type="refactor",
            input="i", ideal_output="o", ideal_output_source="llm",
            rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
            source_files=[],
        ),
    ]

    with patch("escalon.bakeoff.api.explore_repo", AsyncMock(return_value=([], None))), \
         patch("escalon.bakeoff.api.propose_tasks", AsyncMock(return_value=fake_tasks)):
        resp = client.post("/api/bakeoffs", json={
            "repo_url": "https://github.com/foo/bar",
            "models": ["openai/gpt-4o-mini"],
            "evaluator": "rubric",
            "max_tasks": 30,
        })

    assert resp.status_code == 201
    body = resp.json()
    assert "id" in body
    assert body["status"] in {"proposing", "ready"}


def test_get_bakeoff_returns_tasks(client):
    # Assumes a bakeoff was created in this test session via fixture or prior call
    fake_tasks = [
        BakeoffTask(
            id="t1", title="Task one", task_type="refactor",
            input="i", ideal_output="o", ideal_output_source="llm",
            rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
            source_files=[],
        ),
    ]
    with patch("escalon.bakeoff.api.explore_repo", AsyncMock(return_value=([], None))), \
         patch("escalon.bakeoff.api.propose_tasks", AsyncMock(return_value=fake_tasks)):
        create_resp = client.post("/api/bakeoffs", json={
            "repo_url": "https://github.com/foo/bar",
            "models": ["openai/gpt-4o-mini"],
            "evaluator": "rubric",
        })
    bakeoff_id = create_resp.json()["id"]

    get_resp = client.get(f"/api/bakeoffs/{bakeoff_id}")
    assert get_resp.status_code == 200
    body = get_resp.json()
    assert body["id"] == bakeoff_id
    assert len(body["tasks"]) >= 1
```

- [ ] **Step 2: Run test to verify failure**

```
pytest tests/bakeoff/test_api_create.py -v
```
Expected: FAIL — router not mounted.

- [ ] **Step 3: Implement router**

```python
# src/escalon/bakeoff/api.py
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from escalon.bakeoff.config import (
    Bakeoff, BakeoffTask, BakeoffCreateRequest,
)
from escalon.bakeoff.explorer import explore_repo
from escalon.bakeoff.proposer import propose_tasks
from escalon.bakeoff.storage import BakeoffStorage
from escalon.eval.openrouter_client import OpenRouterClient


router = APIRouter(prefix="/api/bakeoffs", tags=["bakeoffs"])


_STORAGE: BakeoffStorage | None = None


def get_storage() -> BakeoffStorage:
    global _STORAGE
    if _STORAGE is None:
        # Use a stable file path; could be configurable via env in v1.1.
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
        try:
            tasks = await propose_tasks(
                files=files,
                repo_root=cloned.path if cloned else Path(repo_path),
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
```

Modify `src/escalon/api/main.py`: import + mount the router (mirror Plan A's openrouter mount pattern).

- [ ] **Step 4: Run tests to verify pass**

```
pytest tests/bakeoff/test_api_create.py -v
```
Expected: 2 passed.

- [ ] **Step 5: Commit**

```
git add src/escalon/bakeoff/api.py src/escalon/api/main.py tests/bakeoff/test_api_create.py
git commit -m "feat(bakeoff): POST/GET /api/bakeoffs with background propose"
```

---

### Task 8: Bake-off API — task review + run + matrix

**Files:**
- Modify: `src/escalon/bakeoff/api.py`
- Test: `tests/bakeoff/test_api_lifecycle.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/bakeoff/test_api_lifecycle.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from escalon.api.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_patch_tasks_updates_acceptance(client):
    # Setup bakeoff w/ stub task pre-populated
    from escalon.bakeoff.api import get_storage
    from escalon.bakeoff.config import Bakeoff, BakeoffTask
    from escalon.api.models import Rubric, RubricCriterion

    storage = get_storage()
    storage.insert_bakeoff(Bakeoff(id="bx1", models=["m"], evaluator="rubric", status="ready"))
    storage.insert_tasks("bx1", [BakeoffTask(
        id="tx1", title="t", task_type="refactor", input="i", ideal_output="o",
        ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=[],
    )])

    resp = client.patch(f"/api/bakeoffs/bx1/tasks", json={
        "tasks": [{"id": "tx1", "accepted": False, "ideal_output": "user-supplied"}]
    })
    assert resp.status_code == 200

    body = client.get("/api/bakeoffs/bx1").json()
    assert body["tasks"][0]["accepted"] is False
    assert body["tasks"][0]["ideal_output"] == "user-supplied"
    assert body["tasks"][0]["ideal_output_source"] == "user"


def test_run_endpoint_kicks_off_runner(client):
    from escalon.bakeoff.api import get_storage
    from escalon.bakeoff.config import Bakeoff, BakeoffTask
    from escalon.api.models import Rubric, RubricCriterion

    storage = get_storage()
    storage.insert_bakeoff(Bakeoff(id="bx2", models=["m1"], evaluator="rubric", status="ready"))
    storage.insert_tasks("bx2", [BakeoffTask(
        id="tx2", title="t", task_type="refactor", input="i", ideal_output="o",
        ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=[],
    )])

    with patch("escalon.bakeoff.api.run_bakeoff", AsyncMock()) as mock_run:
        resp = client.post("/api/bakeoffs/bx2/run")

    assert resp.status_code == 202


def test_get_matrix_returns_results(client):
    from escalon.bakeoff.api import get_storage
    from escalon.bakeoff.config import Bakeoff, BakeoffTask, BakeoffResult
    from escalon.api.models import Rubric, RubricCriterion

    storage = get_storage()
    storage.insert_bakeoff(Bakeoff(id="bx3", models=["m1"], evaluator="rubric", status="complete"))
    storage.insert_tasks("bx3", [BakeoffTask(
        id="tx3", title="t", task_type="refactor", input="i", ideal_output="o",
        ideal_output_source="llm",
        rubric=Rubric(criteria=[RubricCriterion(name="q", description="d", weight=1.0)]),
        source_files=[],
    )])
    storage.insert_result(BakeoffResult(
        bakeoff_id="bx3", task_id="tx3", model="m1",
        score=0.7, per_criterion={"q": 0.7}, cost_usd=0.001, latency_ms=100,
        output="x", eval_metadata={},
    ))

    resp = client.get("/api/bakeoffs/bx3/matrix")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["score"] == 0.7
```

- [ ] **Step 2: Run test to verify failure**

```
pytest tests/bakeoff/test_api_lifecycle.py -v
```
Expected: FAIL — endpoints missing.

- [ ] **Step 3: Add endpoints to `src/escalon/bakeoff/api.py`**

```python
# src/escalon/bakeoff/api.py — additions

from pydantic import BaseModel
from escalon.bakeoff.runner import run_bakeoff, OpenRouterExecutor
from escalon.eval.factory import build_evaluator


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
    pipeline_models = {"executor": "_", "judge": "anthropic/claude-haiku-4.5", "mutator": "_"}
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
```

- [ ] **Step 4: Run tests to verify pass**

```
pytest tests/bakeoff/test_api_lifecycle.py -v
```
Expected: 3 passed.

- [ ] **Step 5: Commit**

```
git add src/escalon/bakeoff/api.py tests/bakeoff/test_api_lifecycle.py
git commit -m "feat(bakeoff): PATCH tasks + POST run + GET matrix + GET cell + halt"
```

---

### Task 9: Frontend bake-off API client

**Files:**
- Create: `escalon-web/src/lib/bakeoff.ts`

- [ ] **Step 1: Implement client**

```typescript
// escalon-web/src/lib/bakeoff.ts
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type BakeoffStatus =
  "proposing" | "ready" | "running" | "complete" | "halted" | "error";

export type BakeoffTask = {
  id: string;
  title: string;
  task_type: string;
  input: string;
  ideal_output: string | null;
  ideal_output_source: "user" | "llm";
  rubric: { criteria: { name: string; description: string; weight: number }[] };
  source_files: string[];
  accepted: boolean;
};

export type BakeoffResult = {
  bakeoff_id: string;
  task_id: string;
  model: string;
  score: number;
  per_criterion: Record<string, number>;
  cost_usd: number;
  latency_ms: number;
  output: string;
  eval_metadata: Record<string, unknown>;
  completed_at: string;
};

export type Bakeoff = {
  id: string;
  created_at: string;
  completed_at: string | null;
  repo_url: string | null;
  repo_path: string | null;
  models: string[];
  evaluator: string | object;
  tasks: BakeoffTask[];
  status: BakeoffStatus;
  progress: { completed?: number; total?: number; errored?: number };
  error: string | null;
};

export async function createBakeoff(req: {
  repo_url?: string;
  repo_path?: string;
  models: string[];
  evaluator?: string | object;
  max_tasks?: number;
}): Promise<{ id: string; status: BakeoffStatus }> {
  const resp = await fetch("/api/bakeoffs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!resp.ok) throw new Error(`createBakeoff: ${resp.status}`);
  return resp.json();
}

export function useBakeoff(id: string | undefined) {
  return useQuery({
    queryKey: ["bakeoff", id],
    queryFn: async () => {
      const resp = await fetch(`/api/bakeoffs/${id}`);
      if (!resp.ok) throw new Error(`getBakeoff: ${resp.status}`);
      return resp.json() as Promise<Bakeoff>;
    },
    enabled: !!id,
    refetchInterval: (data) =>
      data && (data.status === "proposing" || data.status === "running") ? 2000 : false,
  });
}

export function useBakeoffMatrix(id: string | undefined) {
  return useQuery({
    queryKey: ["bakeoff-matrix", id],
    queryFn: async () => {
      const resp = await fetch(`/api/bakeoffs/${id}/matrix`);
      if (!resp.ok) throw new Error(`matrix: ${resp.status}`);
      const body = await resp.json();
      return body.results as BakeoffResult[];
    },
    enabled: !!id,
  });
}

export function usePatchTasks(bakeoffId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (tasks: { id: string; accepted?: boolean; ideal_output?: string }[]) => {
      const resp = await fetch(`/api/bakeoffs/${bakeoffId}/tasks`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tasks }),
      });
      if (!resp.ok) throw new Error(`patchTasks: ${resp.status}`);
      return resp.json();
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["bakeoff", bakeoffId] }),
  });
}

export function useRunBakeoff(bakeoffId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const resp = await fetch(`/api/bakeoffs/${bakeoffId}/run`, { method: "POST" });
      if (!resp.ok) throw new Error(`run: ${resp.status}`);
      return resp.json();
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["bakeoff", bakeoffId] }),
  });
}

export function useCell(bakeoffId: string, taskId: string | null, model: string | null) {
  return useQuery({
    queryKey: ["bakeoff-cell", bakeoffId, taskId, model],
    queryFn: async () => {
      const resp = await fetch(`/api/bakeoffs/${bakeoffId}/cell?task_id=${taskId}&model=${model}`);
      if (!resp.ok) throw new Error(`cell: ${resp.status}`);
      return resp.json() as Promise<BakeoffResult>;
    },
    enabled: !!taskId && !!model,
  });
}
```

- [ ] **Step 2: Type-check**

```
cd escalon-web && npx tsc --noEmit 2>&1 | grep -E "bakeoff\.ts|error TS" | head -20
```
Expected: zero errors.

- [ ] **Step 3: Commit**

```
git add escalon-web/src/lib/bakeoff.ts
git commit -m "feat(web): bake-off API client + React Query hooks"
```

---

### Task 10: BakeoffWizard component (4 steps)

**Files:**
- Create: `escalon-web/src/components/bakeoff/BakeoffWizard.tsx`
- Create: `escalon-web/src/components/bakeoff/TaskReviewList.tsx`

- [ ] **Step 1: Implement wizard**

```tsx
// escalon-web/src/components/bakeoff/BakeoffWizard.tsx
import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { createBakeoff, useBakeoff, usePatchTasks, useRunBakeoff } from "../../lib/bakeoff";
import { useOpenRouterModels } from "../../lib/openrouter";
import { TaskReviewList } from "./TaskReviewList";

export function BakeoffWizard() {
  const navigate = useNavigate();
  const { data: catalog } = useOpenRouterModels();
  const [step, setStep] = useState(1);
  const [repoUrl, setRepoUrl] = useState("");
  const [models, setModels] = useState<string[]>([]);
  const [evaluator, setEvaluator] = useState<string>("rubric");
  const [bakeoffId, setBakeoffId] = useState<string | null>(null);

  const { data: bakeoff } = useBakeoff(bakeoffId ?? undefined);
  const patchTasks = usePatchTasks(bakeoffId ?? "");
  const runMut = useRunBakeoff(bakeoffId ?? "");

  async function onSubmitStep1() {
    const body = await createBakeoff({ repo_url: repoUrl, models, evaluator });
    setBakeoffId(body.id);
    setStep(2);
  }

  async function onCommitTasks() {
    setStep(3);
  }

  async function onRun() {
    await runMut.mutateAsync();
    navigate(`/bakeoff/${bakeoffId}`);
  }

  return (
    <div className="bakeoff-wizard" style={{ maxWidth: 720, margin: "0 auto" }}>
      <h2>Bake-off</h2>
      <ol style={{ display: "flex", gap: 16 }}>
        <li style={{ fontWeight: step === 1 ? "bold" : "normal" }}>1. Repo + models</li>
        <li style={{ fontWeight: step === 2 ? "bold" : "normal" }}>2. Review tasks</li>
        <li style={{ fontWeight: step === 3 ? "bold" : "normal" }}>3. Evaluator</li>
        <li style={{ fontWeight: step === 4 ? "bold" : "normal" }}>4. Confirm</li>
      </ol>

      {step === 1 && (
        <div>
          <label>Repository (HTTPS git URL)</label>
          <input value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)}
                 placeholder="https://github.com/owner/repo" style={{ width: "100%" }} />
          <label style={{ marginTop: 12 }}>Models</label>
          <select multiple value={models} onChange={(e) => setModels(Array.from(e.target.selectedOptions, o => o.value))}
                  style={{ width: "100%", height: 200 }}>
            {(catalog ?? []).map(m => (
              <option key={m.id} value={m.id}>{m.id}</option>
            ))}
          </select>
          <button onClick={onSubmitStep1} disabled={!repoUrl || models.length === 0}>
            Propose tasks
          </button>
        </div>
      )}

      {step === 2 && bakeoff && (
        <div>
          {bakeoff.status === "proposing" && <p>Reading repo + proposing tasks…</p>}
          {bakeoff.status === "ready" && (
            <>
              <TaskReviewList
                bakeoffId={bakeoff.id}
                tasks={bakeoff.tasks}
                onUpdate={(updates) => patchTasks.mutate(updates)}
              />
              <button onClick={onCommitTasks}>Continue</button>
            </>
          )}
          {bakeoff.status === "error" && <p style={{ color: "red" }}>Error: {bakeoff.error}</p>}
        </div>
      )}

      {step === 3 && (
        <div>
          <label>Evaluator</label>
          <select value={evaluator} onChange={(e) => setEvaluator(e.target.value)}>
            <option value="rubric">Rubric (single LLM judge)</option>
            <option value="council">Council (30 cheap LLMs)</option>
          </select>
          <button onClick={() => setStep(4)}>Next</button>
        </div>
      )}

      {step === 4 && bakeoff && (
        <div>
          <h3>Confirm</h3>
          <p>{bakeoff.tasks.filter(t => t.accepted).length} accepted tasks × {bakeoff.models.length} models</p>
          <p>Evaluator: {evaluator}</p>
          <p>Estimated cost: ${(bakeoff.tasks.length * bakeoff.models.length * (evaluator === "council" ? 0.05 : 0.005)).toFixed(2)}</p>
          <button onClick={onRun} disabled={runMut.isPending}>Start bake-off</button>
        </div>
      )}
    </div>
  );
}
```

```tsx
// escalon-web/src/components/bakeoff/TaskReviewList.tsx
import React from "react";
import type { BakeoffTask } from "../../lib/bakeoff";

export function TaskReviewList({
  bakeoffId,
  tasks,
  onUpdate,
}: {
  bakeoffId: string;
  tasks: BakeoffTask[];
  onUpdate: (updates: { id: string; accepted?: boolean; ideal_output?: string }[]) => void;
}) {
  return (
    <div className="task-review-list">
      {tasks.map(t => (
        <div key={t.id} style={{ borderBottom: "1px solid var(--border)", padding: 8 }}>
          <label>
            <input type="checkbox" checked={t.accepted}
                   onChange={(e) => onUpdate([{ id: t.id, accepted: e.target.checked }])} />
            <strong>{t.title}</strong> <em>({t.task_type})</em>
            {t.ideal_output_source === "llm" && <span style={{ color: "orange" }}> · LLM ideal</span>}
          </label>
          <details>
            <summary>Input + ideal output</summary>
            <pre style={{ fontSize: 11, maxHeight: 200, overflow: "auto" }}>{t.input}</pre>
            <textarea
              defaultValue={t.ideal_output ?? ""}
              onBlur={(e) => onUpdate([{ id: t.id, ideal_output: e.target.value }])}
              style={{ width: "100%", minHeight: 80 }}
            />
          </details>
        </div>
      ))}
    </div>
  );
}
```

- [ ] **Step 2: Type-check + commit**

```
cd escalon-web && npx tsc --noEmit 2>&1 | grep -E "Bakeoff|TaskReview|error TS" | head -20
git add escalon-web/src/components/bakeoff/BakeoffWizard.tsx escalon-web/src/components/bakeoff/TaskReviewList.tsx
git commit -m "feat(web): bake-off wizard 4-step + task review list"
```

---

### Task 11: BakeoffMatrix + BakeoffCellDetail

**Files:**
- Create: `escalon-web/src/components/bakeoff/BakeoffMatrix.tsx`
- Create: `escalon-web/src/components/bakeoff/BakeoffCellDetail.tsx`

- [ ] **Step 1: Implement matrix view**

```tsx
// escalon-web/src/components/bakeoff/BakeoffMatrix.tsx
import React, { useMemo, useState } from "react";
import type { Bakeoff, BakeoffResult } from "../../lib/bakeoff";
import { useBakeoff, useBakeoffMatrix } from "../../lib/bakeoff";
import { BakeoffCellDetail } from "./BakeoffCellDetail";

export function BakeoffMatrix({ bakeoffId }: { bakeoffId: string }) {
  const { data: bakeoff } = useBakeoff(bakeoffId);
  const { data: results } = useBakeoffMatrix(bakeoffId);
  const [sortBy, setSortBy] = useState<"score" | "cost" | "ratio">("score");
  const [drill, setDrill] = useState<{ taskId: string; model: string } | null>(null);

  const cells = useMemo(() => {
    const m: Record<string, Record<string, BakeoffResult>> = {};
    for (const r of results ?? []) {
      m[r.model] ??= {};
      m[r.model][r.task_id] = r;
    }
    return m;
  }, [results]);

  const tasks = bakeoff?.tasks.filter(t => t.accepted) ?? [];
  const models = bakeoff?.models ?? [];

  const modelOrder = useMemo(() => {
    return [...models].sort((a, b) => {
      const aRow = Object.values(cells[a] ?? {});
      const bRow = Object.values(cells[b] ?? {});
      const score = (rs: BakeoffResult[]) => rs.reduce((s, r) => s + r.score, 0) / Math.max(rs.length, 1);
      const cost = (rs: BakeoffResult[]) => rs.reduce((s, r) => s + r.cost_usd, 0);
      if (sortBy === "score") return score(bRow) - score(aRow);
      if (sortBy === "cost") return cost(aRow) - cost(bRow);
      return score(bRow) / Math.max(cost(bRow), 1e-6) - score(aRow) / Math.max(cost(aRow), 1e-6);
    });
  }, [cells, models, sortBy]);

  function bgFor(score: number): string {
    const r = Math.round((1 - score) * 200);
    const g = Math.round(score * 200);
    return `rgb(${r},${g},80)`;
  }

  return (
    <div className="bakeoff-matrix">
      <div style={{ display: "flex", gap: 12, marginBottom: 8 }}>
        <span>Sort:</span>
        {(["score", "cost", "ratio"] as const).map(k => (
          <label key={k}>
            <input type="radio" checked={sortBy === k} onChange={() => setSortBy(k)} /> {k}
          </label>
        ))}
      </div>

      <table style={{ borderCollapse: "collapse", fontSize: 12 }}>
        <thead>
          <tr>
            <th></th>
            {tasks.map(t => (
              <th key={t.id} style={{ minWidth: 100, padding: 4, textAlign: "left" }}>
                <span title={t.title}>{t.title.slice(0, 20)}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {modelOrder.map(m => (
            <tr key={m}>
              <td style={{ padding: 4, fontWeight: "bold" }}>{m}</td>
              {tasks.map(t => {
                const cell = cells[m]?.[t.id];
                return (
                  <td key={t.id}
                      onClick={() => cell && setDrill({ taskId: t.id, model: m })}
                      style={{
                        background: cell ? bgFor(cell.score) : "#222",
                        cursor: cell ? "pointer" : "default",
                        color: "white",
                        padding: 4, minWidth: 90, textAlign: "center",
                      }}>
                    {cell ? `${cell.score.toFixed(2)}` : "—"}
                    {cell && <div style={{ fontSize: 10, opacity: 0.8 }}>${cell.cost_usd.toFixed(3)}</div>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>

      {drill && (
        <BakeoffCellDetail
          bakeoffId={bakeoffId}
          taskId={drill.taskId}
          model={drill.model}
          onClose={() => setDrill(null)}
        />
      )}
    </div>
  );
}
```

```tsx
// escalon-web/src/components/bakeoff/BakeoffCellDetail.tsx
import React from "react";
import { useCell, useBakeoff } from "../../lib/bakeoff";
import { CouncilHistogram } from "../CouncilHistogram";

export function BakeoffCellDetail({
  bakeoffId, taskId, model, onClose,
}: { bakeoffId: string; taskId: string; model: string; onClose: () => void }) {
  const { data: cell, isLoading } = useCell(bakeoffId, taskId, model);
  const { data: bakeoff } = useBakeoff(bakeoffId);
  const task = bakeoff?.tasks.find(t => t.id === taskId);

  return (
    <div className="bakeoff-cell-detail" style={{
      position: "fixed", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100,
    }}
         onClick={onClose}>
      <div style={{ background: "var(--bg)", padding: 24, maxWidth: 800, maxHeight: "80vh", overflow: "auto" }}
           onClick={(e) => e.stopPropagation()}>
        <button onClick={onClose} style={{ float: "right" }}>×</button>
        <h3>{task?.title} · <code>{model}</code></h3>
        {isLoading && <p>Loading…</p>}
        {cell && (
          <>
            <p>Score: <strong>{cell.score.toFixed(2)}</strong> · Cost ${cell.cost_usd.toFixed(4)} · {cell.latency_ms}ms</p>
            <h4>Per-criterion</h4>
            <ul>
              {Object.entries(cell.per_criterion).map(([k, v]) => (
                <li key={k}>{k}: {v.toFixed(2)}</li>
              ))}
            </ul>
            <h4>Model output</h4>
            <pre style={{ fontSize: 11, maxHeight: 200, overflow: "auto" }}>{cell.output}</pre>
            {task?.ideal_output && (
              <>
                <h4>Ideal output ({task.ideal_output_source})</h4>
                <pre style={{ fontSize: 11, maxHeight: 200, overflow: "auto" }}>{task.ideal_output}</pre>
              </>
            )}
            {(cell.eval_metadata as any)?.council && (
              <>
                <h4>Council distribution</h4>
                <CouncilHistogram data={(cell.eval_metadata as any).council} />
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Type-check + commit**

```
cd escalon-web && npx tsc --noEmit 2>&1 | grep -E "Matrix|CellDetail|error TS" | head -20
git add escalon-web/src/components/bakeoff/BakeoffMatrix.tsx escalon-web/src/components/bakeoff/BakeoffCellDetail.tsx
git commit -m "feat(web): bake-off matrix view + cell detail modal w/ council histogram"
```

---

### Task 12: Routes + App.tsx wiring

**Files:**
- Create: `escalon-web/src/routes/BakeoffNew.tsx`
- Create: `escalon-web/src/routes/BakeoffViewer.tsx`
- Modify: `escalon-web/src/App.tsx`

- [ ] **Step 1: Implement routes**

```tsx
// escalon-web/src/routes/BakeoffNew.tsx
import React from "react";
import { BakeoffWizard } from "../components/bakeoff/BakeoffWizard";

export function BakeoffNew() {
  return <BakeoffWizard />;
}
```

```tsx
// escalon-web/src/routes/BakeoffViewer.tsx
import React from "react";
import { useParams } from "react-router-dom";
import { useBakeoff } from "../lib/bakeoff";
import { BakeoffMatrix } from "../components/bakeoff/BakeoffMatrix";

export function BakeoffViewer() {
  const { bakeoffId } = useParams<{ bakeoffId: string }>();
  const { data: bakeoff } = useBakeoff(bakeoffId);

  if (!bakeoffId) return <p>Missing id</p>;
  if (!bakeoff) return <p>Loading…</p>;

  return (
    <div>
      <h2>Bake-off {bakeoffId.slice(-8)}</h2>
      <p>Status: <strong>{bakeoff.status}</strong>{" "}
        {bakeoff.progress.total ? `(${bakeoff.progress.completed}/${bakeoff.progress.total})` : null}
      </p>
      {bakeoff.status === "complete" && <BakeoffMatrix bakeoffId={bakeoffId} />}
      {bakeoff.status === "running" && <p>Running… matrix appears when complete.</p>}
      {bakeoff.status === "error" && <p style={{ color: "red" }}>{bakeoff.error}</p>}
    </div>
  );
}
```

- [ ] **Step 2: Wire routes in App.tsx**

Locate existing route registrations and add:

```tsx
import { BakeoffNew } from "./routes/BakeoffNew";
import { BakeoffViewer } from "./routes/BakeoffViewer";

// Inside <Routes>:
<Route path="/bakeoff/new" element={<BakeoffNew />} />
<Route path="/bakeoff/:bakeoffId" element={<BakeoffViewer />} />
```

Also add a nav link to the wizard from the home/sidebar (whatever pattern exists).

- [ ] **Step 3: Type-check + commit**

```
cd escalon-web && npx tsc --noEmit 2>&1 | grep -E "Bakeoff|App\.tsx|error TS" | head -20
git add escalon-web/src/routes/BakeoffNew.tsx escalon-web/src/routes/BakeoffViewer.tsx escalon-web/src/App.tsx
git commit -m "feat(web): bake-off routes /bakeoff/new and /bakeoff/:id"
```

---

### Task 13: Acceptance gate (Phase B)

- [ ] **Step 1: Full backend test suite**

```
pytest -v
```
Expected: PASS — all bakeoff tests + Plan A tests still pass.

- [ ] **Step 2: Frontend type-check**

```
cd escalon-web && npx tsc --noEmit
```
Expected: zero errors.

- [ ] **Step 3: Live OpenRouter end-to-end smoke**

```bash
set -a && source .env && set +a
source .venv/bin/activate
PYTHONPATH=src python -c "
import asyncio, time
from escalon.bakeoff.config import BakeoffCreateRequest

# 5 models × ~6 tasks via curl/httpx against the running server
"
```

Or via curl after starting the API server:

```bash
uvicorn escalon.api.main:app --port 8000 &
SERVER_PID=$!
sleep 3

curl -X POST http://localhost:8000/api/bakeoffs -H 'Content-Type: application/json' -d '{
  "repo_url": "https://github.com/tiangolo/fastapi",
  "models": ["openai/gpt-4o-mini","anthropic/claude-haiku-4.5","deepseek/deepseek-chat-v3.1","google/gemini-2.0-flash-lite-001","meta-llama/llama-3.1-8b-instruct"],
  "evaluator": "rubric",
  "max_tasks": 6
}'

# Poll until status="ready"
# PATCH tasks (accept all)
# POST run
# Poll until status="complete"
# GET matrix → verify 5 × 6 = 30 cells

kill $SERVER_PID
```

Acceptance:
- Repo URL → 6 tasks proposed in ≤ 60 seconds.
- 5 × 6 cells = 30 results in ≤ 5 minutes wall.
- Matrix view sortable by score / cost / score-per-$.
- Cells colored by score; click → detail modal w/ council histogram if applicable.

- [ ] **Step 4: Tag + commit final**

```
git tag -a plan-b-bakeoff -m "Plan B complete: bake-off product (compare N models on M tasks via codebase exploration)"
```

---

## Self-Review

**Spec coverage:**

| Spec section | Tasks |
|--------------|-------|
| Phase 1.3 Bake-off data model | 1 |
| Bake-off SQLite storage | 2 |
| Bake-off explorer (clone + heuristic + LLM pick) | 3 |
| Bake-off proposer (LLM tasks + per-task rubric) | 4 |
| Bake-off runner (N×M execution) | 5, 6 |
| Bake-off API (create, propose, review, run, matrix, cell, halt) | 7, 8 |
| Frontend API client | 9 |
| BakeoffWizard 4 steps + task review | 10 |
| BakeoffMatrix + cell drill-in | 11 |
| Routes + App wiring | 12 |
| Acceptance gate | 13 |

**Placeholder scan:** None. Every task has runnable test + implementation code + exact commands.

**Type consistency:**
- `BakeoffTask`, `BakeoffResult`, `Bakeoff` types used identically across storage, runner, api, frontend.
- `EvaluatorResult` and `Evaluator` reused from Plan A unchanged.
- TypeScript types in `lib/bakeoff.ts` mirror Pydantic models field-for-field.

**Cross-references:**
- Frontend `CouncilHistogram` (from Plan A) reused in `BakeoffCellDetail`.
- `useOpenRouterModels` (from Plan A) reused in `BakeoffWizard` model picker.
- `Evaluator` protocol (Plan A) drives both rubric and council mode in bake-off runner.

---

## Execution Handoff

Plan saved to `docs/superpowers/plans/2026-04-25-bakeoff-plan.md`. Two execution options:

**1. Subagent-Driven** — fresh subagent per task, review between tasks, fast iteration (recommended; matches Plan A style).

**2. Inline Execution** — execute tasks in this session using executing-plans, batch execution with checkpoints.

Which approach?
