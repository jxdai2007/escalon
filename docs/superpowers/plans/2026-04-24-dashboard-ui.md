# Dashboard UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship Layer 6 — escalon's dashboard UI. Backend API extensions enabling the UI + frontend project scaffold (Vite + React + TypeScript + Tailwind + React Flow) with types, API client, SSE manager, zustand store, and router wired. The teammate + Claude Design builds the actual JSX components against this scaffold.

**Architecture:** Two deliverables: (1) Python FastAPI additions to `src/escalon/api/` — 5 new endpoints the UI needs. (2) Separate Node project at `escalon-web/` next to the backend — Vite SPA with all non-visual plumbing wired (routing, state, data fetching, SSE, TypeScript contracts). JSX is left as minimal stubs marked for Claude Design to fill.

**Tech Stack (backend):** Python 3.12, FastAPI, sse-starlette, sqlite3 (stdlib). Existing escalon patterns.

**Tech Stack (frontend):** React 18, TypeScript 5, Vite 5, React Router 6, Tailwind CSS v4, @xyflow/react, @tanstack/react-query, zustand.

**Spec reference:** `/Users/jollenshoulddai/Desktop/escalon/docs/superpowers/specs/2026-04-24-dashboard-ui-design.md`

**Scope:** MUST-SHIP items from spec §13 only. Stretch features (directives wired end-to-end, pause/resume/halt functional, compare runs, PNG export) are separate plans.

---

## File Structure

### Backend additions (Python)

```
src/escalon/api/
├── loops.py             # MODIFY — add 5 endpoints below existing POST/GET
└── reference_agents.py  # CREATE — stub data for the 3 demo agents

src/escalon/loop/
└── background.py        # CREATE — async task runner for POST /start

tests/loop/
├── test_api_list.py            # CREATE
├── test_api_start.py           # CREATE
├── test_api_node_detail.py     # CREATE
├── test_api_reference_agents.py# CREATE
└── test_api_dataset_match.py   # CREATE
```

### Frontend (new Node project)

```
escalon-web/                           # NEW top-level directory (next to src/, tests/)
├── package.json
├── vite.config.ts
├── tailwind.config.ts
├── postcss.config.js
├── tsconfig.json
├── index.html
├── .env.development
├── .env.example
├── src/
│   ├── main.tsx
│   ├── App.tsx                      # Router root
│   ├── routes/
│   │   ├── LoopList.tsx             # / — stub for Claude Design
│   │   ├── LoopViewer.tsx           # /loops/:id — stub
│   │   └── NewLoop.tsx              # /new — stub
│   ├── components/
│   │   ├── Sidebar.tsx              # stub
│   │   ├── Header.tsx               # stub
│   │   ├── LineageTree.tsx          # stub (React Flow wrapper)
│   │   ├── NodeDetailPanel.tsx      # stub
│   │   ├── EventLog.tsx             # stub
│   │   ├── CurrentBestCard.tsx      # stub
│   │   ├── DirectiveForm.tsx        # stub
│   │   ├── Sparkline.tsx            # stub
│   │   └── wizard/
│   │       ├── Step1Agent.tsx       # stub
│   │       ├── Step2EvalData.tsx    # stub
│   │       └── Step3Budget.tsx      # stub
│   ├── lib/
│   │   ├── api.ts                   # FULL IMPLEMENTATION
│   │   ├── sse.ts                   # FULL IMPLEMENTATION
│   │   ├── types.ts                 # FULL IMPLEMENTATION
│   │   └── queryClient.ts           # FULL (react-query setup)
│   ├── store/
│   │   └── useLoopStore.ts          # FULL IMPLEMENTATION
│   └── design-system/
│       ├── tokens.css               # CSS variables (Modal-inspired)
│       └── global.css               # Tailwind entry
├── public/
│   └── (favicon.svg etc.)
└── README.md                        # tells teammate how to run
```

### Handoff docs for teammate + Claude Design

```
docs/superpowers/specs/
└── design-system.md      # CREATE — Modal-inspired design tokens + anti-patterns
```

---

## Task 1: Backend — `GET /api/reference-agents`

Wizard Step 1 needs a list of built-in reference agents users can pick from.

**Files:**
- Create: `src/escalon/api/reference_agents.py`
- Modify: `src/escalon/api/loops.py` (add import + mount)
- Test: `tests/loop/test_api_reference_agents.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_api_reference_agents.py`:

```python
"""Tests for /api/reference-agents endpoint. Spec §7.2."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_list_reference_agents(client):
    resp = client.get("/api/reference-agents")
    assert resp.status_code == 200
    body = resp.json()
    assert "agents" in body
    assert len(body["agents"]) == 3
    ids = {a["agent_id"] for a in body["agents"]}
    assert ids == {"humor", "coder", "rag"}


def test_reference_agents_have_required_fields(client):
    resp = client.get("/api/reference-agents")
    for a in resp.json()["agents"]:
        assert "agent_id" in a
        assert "archetype" in a
        assert "task_description" in a
        assert "default_eval_batch" in a
```

- [ ] **Step 2: Verify failure**

Run: `cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_reference_agents.py -v`
Expected: 404 (endpoint not present).

- [ ] **Step 3: Create reference_agents.py**

Create `src/escalon/api/reference_agents.py`:

```python
"""Reference agent catalog for the wizard. Spec §7.2."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["reference-agents"])


REFERENCE_AGENTS = [
    {
        "agent_id": "humor",
        "archetype": "solo",
        "task_description": "Write a funny caption for a New Yorker cartoon given its scene description.",
        "default_eval_batch": [
            {"input": "Two fish swimming near a 'No Fishing' sign"},
            {"input": "A dog at a cocktail party wearing a tiny tie"},
            {"input": "Office worker whose computer screen shows 'Have you tried unplugging yourself?'"},
        ],
    },
    {
        "agent_id": "coder",
        "archetype": "multi-agent",
        "task_description": "Solve HumanEval-style Python function problems given a docstring and signature.",
        "default_eval_batch": [
            {"input": "def add(a, b):\n    '''Return a + b.'''", "ideal_output": "return a + b"},
            {"input": "def is_even(n):\n    '''True if n is even.'''", "ideal_output": "return n % 2 == 0"},
        ],
    },
    {
        "agent_id": "rag",
        "archetype": "tool-heavy",
        "task_description": "Answer multi-hop factoid questions using search and lookup tools (HotpotQA style).",
        "default_eval_batch": [
            {"input": "What country is the river that flows through Paris located in?", "ideal_output": "France"},
        ],
    },
]


@router.get("/reference-agents")
async def list_reference_agents() -> dict:
    return {"agents": REFERENCE_AGENTS}
```

- [ ] **Step 4: Mount router in main.py**

Open `src/escalon/api/main.py`. Inside `create_app()`, after `app.include_router(loops_router)`, add:

```python
from .reference_agents import router as reference_agents_router
app.include_router(reference_agents_router)
```

- [ ] **Step 5: Verify passing**

Run: `cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_reference_agents.py -v`
Expected: 2 passed.

- [ ] **Step 6: Ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/api/reference_agents.py src/escalon/api/main.py tests/loop/test_api_reference_agents.py
git add src/escalon/api/reference_agents.py src/escalon/api/main.py tests/loop/test_api_reference_agents.py
git commit -m "feat(api): GET /api/reference-agents for wizard step 1"
```

**No Co-Authored-By line.**

---

## Task 2: Backend — `GET /api/datasets/match`

Wizard Step 2 uses this to suggest benchmark datasets matching the task description.

**Files:**
- Modify: `src/escalon/api/reference_agents.py` (append to file, or split — pick split if it grows > 150 lines)
- Test: `tests/loop/test_api_dataset_match.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_api_dataset_match.py`:

```python
"""Tests for /api/datasets/match endpoint. Spec §7.2."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_match_humaneval_from_code_keywords(client):
    resp = client.get("/api/datasets/match",
                      params={"task": "Solve Python HumanEval coding problems"})
    assert resp.status_code == 200
    matches = resp.json()["matches"]
    assert len(matches) >= 1
    assert matches[0]["dataset_id"] == "humaneval"


def test_match_hotpotqa_from_multi_hop_keywords(client):
    resp = client.get("/api/datasets/match",
                      params={"task": "Multi-hop factoid question answering"})
    matches = resp.json()["matches"]
    assert any(m["dataset_id"] == "hotpotqa" for m in matches)


def test_match_empty_when_no_signal(client):
    resp = client.get("/api/datasets/match",
                      params={"task": "Generate unique creative fantasy character backstories"})
    matches = resp.json()["matches"]
    assert matches == []                  # no built-in dataset for this


def test_match_response_shape(client):
    resp = client.get("/api/datasets/match", params={"task": "humor captions"})
    for m in resp.json()["matches"]:
        assert "dataset_id" in m
        assert "name" in m
        assert "source" in m
        assert "n_samples" in m
        assert "confidence" in m
```

- [ ] **Step 2: Verify failure**

Run: `cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_dataset_match.py -v`
Expected: 404s.

- [ ] **Step 3: Append to reference_agents.py**

Append to `src/escalon/api/reference_agents.py`:

```python
from fastapi import Query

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
            "confidence": min(hits / len(ds["keywords"]) * 2, 1.0),     # rough scale
        })
    results.sort(key=lambda m: -m["confidence"])
    return {"matches": results}
```

- [ ] **Step 4: Verify + ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_dataset_match.py -v
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/api/reference_agents.py tests/loop/test_api_dataset_match.py
git add src/escalon/api/reference_agents.py tests/loop/test_api_dataset_match.py
git commit -m "feat(api): GET /api/datasets/match keyword-based suggestions"
```

---

## Task 3: Backend — `GET /api/loops` (list + sparkline data)

Loop list page. Returns loops with derived fields (status, delta, sparkline data).

**Files:**
- Modify: `src/escalon/api/loops.py`
- Test: `tests/loop/test_api_list.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_api_list.py`:

```python
"""Tests for GET /api/loops list endpoint. Spec §7.2."""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from escalon.api.loops import _conn
from escalon.api.main import create_app
from escalon.loop.storage import init_schema, insert_lineage_node, insert_loop


@pytest.fixture
def client_with_seed(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    conn = _conn()
    try:
        # Seed 2 loops with lineage data
        insert_loop(conn, loop_id="L1", agent_id="humor", mode="one_shot",
                    budget_json="{}", continues_from_loop_id=None)
        insert_loop(conn, loop_id="L2", agent_id="coder", mode="one_shot",
                    budget_json="{}", continues_from_loop_id=None)

        # L1: baseline v0 (0.50) → v1 accepted (0.55) → v2 accepted (0.62)
        for nid, parent, score, delta, accepted, layer in [
            ("v0", None, 0.50, 0.0, 1, 0),
            ("v1", "v0", 0.55, 0.05, 1, 1),
            ("v2", "v1", 0.62, 0.07, 1, 2),
            ("v3", "v2", 0.61, -0.01, 0, 2),
        ]:
            insert_lineage_node(
                conn, loop_id="L1", node_id=nid, parent_id=parent,
                version_json='{"id":"' + nid + '"}', score=score,
                delta_from_parent=delta, strategy=None, target=None,
                rationale=None, source="root" if parent is None else "auto",
                failure_reason=None, accepted=accepted, layer=layer,
                diff_json="{}", per_criterion_json="{}",
            )
        # L2: baseline only
        insert_lineage_node(
            conn, loop_id="L2", node_id="v0", parent_id=None,
            version_json='{"id":"v0"}', score=0.40, delta_from_parent=0.0,
            strategy=None, target=None, rationale=None, source="root",
            failure_reason=None, accepted=1, layer=0, diff_json="{}", per_criterion_json="{}",
        )
        # L2 halted
        conn.execute("UPDATE loops SET halt_reason='budget_iter' WHERE id='L2'")
    finally:
        conn.close()
    with TestClient(app) as c:
        yield c


def test_list_returns_loops_most_recent_first(client_with_seed):
    resp = client_with_seed.get("/api/loops")
    assert resp.status_code == 200
    body = resp.json()
    assert "loops" in body
    assert len(body["loops"]) == 2


def test_list_includes_derived_fields(client_with_seed):
    resp = client_with_seed.get("/api/loops")
    loops = resp.json()["loops"]
    l1 = next(l for l in loops if l["id"] == "L1")
    assert l1["status"] == "running"                    # halt_reason IS NULL
    assert l1["baseline_score"] == 0.50
    assert l1["best_score"] == 0.62
    assert abs(l1["delta"] - 0.12) < 1e-6
    assert l1["layers"] == 2
    assert l1["iters"] == 3                              # total children excluding root
    assert l1["score_by_layer"] == [0.50, 0.55, 0.62]    # for sparkline
    assert l1["halt_reason"] is None


def test_list_status_halted(client_with_seed):
    loops = client_with_seed.get("/api/loops").json()["loops"]
    l2 = next(l for l in loops if l["id"] == "L2")
    assert l2["status"] == "halted"
    assert l2["halt_reason"] == "budget_iter"


def test_list_filter_by_status(client_with_seed):
    resp = client_with_seed.get("/api/loops", params={"status": "running"})
    loops = resp.json()["loops"]
    assert len(loops) == 1
    assert loops[0]["id"] == "L1"


def test_list_respects_limit(client_with_seed):
    resp = client_with_seed.get("/api/loops", params={"limit": 1})
    assert len(resp.json()["loops"]) == 1
```

- [ ] **Step 2: Verify failure**

Run: `cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_list.py -v`
Expected: 404.

- [ ] **Step 3: Append to `src/escalon/api/loops.py`**

At the bottom of `src/escalon/api/loops.py`, add:

```python
from fastapi import Query as _Query   # alias if Query already imported from Task 17


@router.get("")
async def list_loops(
    limit: int = _Query(50, ge=1, le=200),
    status: str | None = _Query(None),
) -> dict:
    conn = _conn()
    try:
        status_sql = ""
        params: list = []
        if status == "running":
            status_sql = "WHERE halt_reason IS NULL"
        elif status == "halted":
            status_sql = "WHERE halt_reason IS NOT NULL AND halt_reason NOT IN ('plateau')"
        elif status == "plateau":
            status_sql = "WHERE halt_reason = 'plateau'"
        loop_rows = conn.execute(
            f"SELECT id, agent_id, mode, started_at, halt_reason, halted_at "
            f"FROM loops {status_sql} "
            f"ORDER BY started_at DESC LIMIT ?",
            [*params, limit],
        ).fetchall()

        out: list[dict] = []
        for lr in loop_rows:
            nodes = conn.execute(
                "SELECT id, score, delta_from_parent, accepted, layer, parent_id "
                "FROM lineage_nodes WHERE loop_id=? ORDER BY ts ASC",
                (lr["id"],),
            ).fetchall()
            if not nodes:
                continue
            baseline = nodes[0]["score"]
            accepted_nodes = [n for n in nodes if n["accepted"]]
            best = accepted_nodes[-1]["score"] if accepted_nodes else baseline
            delta = best - baseline
            score_by_layer = [n["score"] for n in accepted_nodes]
            layers = accepted_nodes[-1]["layer"] if accepted_nodes else 0
            iters = sum(1 for n in nodes if n["parent_id"] is not None)

            if lr["halt_reason"] is None:
                status_val = "running"
            elif lr["halt_reason"] == "plateau":
                status_val = "plateau"
            else:
                status_val = "halted"

            out.append({
                "id": lr["id"],
                "name": None,
                "agent_archetype": _archetype_for(lr["agent_id"]),
                "status": status_val,
                "baseline_score": baseline,
                "best_score": best,
                "delta": delta,
                "layers": layers,
                "iters": iters,
                "started_at": lr["started_at"],
                "halt_reason": lr["halt_reason"],
                "score_by_layer": score_by_layer,
            })
        return {"loops": out}
    finally:
        conn.close()


def _archetype_for(agent_id: str) -> str:
    # Cheap lookup. Archetype for known reference agents; "solo" as default.
    return {
        "humor": "solo",
        "coder": "multi-agent",
        "rag": "tool-heavy",
    }.get(agent_id, "solo")
```

If `Query` is already imported at the top of the file, drop the `_Query` alias and just use `Query`. Check Task 17 output to see existing imports and simplify.

- [ ] **Step 4: Verify + ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_list.py -v
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/api/loops.py tests/loop/test_api_list.py
git add src/escalon/api/loops.py tests/loop/test_api_list.py
git commit -m "feat(api): GET /api/loops list with derived status + sparkline data"
```

---

## Task 4: Backend — `GET /api/loops/{id}/nodes/{node_id}`

Returns full node detail (all stored fields + top-3 worst failing traces for rejected nodes).

**Files:**
- Modify: `src/escalon/api/loops.py`
- Test: `tests/loop/test_api_node_detail.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_api_node_detail.py`:

```python
"""Tests for GET /api/loops/{id}/nodes/{node_id}. Spec §7.2."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from escalon.api.loops import _conn
from escalon.api.main import create_app
from escalon.loop.storage import insert_lineage_node, insert_loop


@pytest.fixture
def client_with_node(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    conn = _conn()
    try:
        insert_loop(conn, loop_id="L1", agent_id="humor", mode="one_shot",
                    budget_json="{}", continues_from_loop_id=None)
        insert_lineage_node(
            conn, loop_id="L1", node_id="v0", parent_id=None,
            version_json='{"id":"v0","spec":{"blocks":[]}}',
            score=0.50, delta_from_parent=0.0, strategy=None, target=None,
            rationale=None, source="root", failure_reason=None, accepted=1,
            layer=0, diff_json="{}", per_criterion_json='{"c1":0.5}',
        )
        insert_lineage_node(
            conn, loop_id="L1", node_id="v1", parent_id="v0",
            version_json='{"id":"v1"}', score=0.45, delta_from_parent=-0.05,
            strategy="prompt-rewrite", target="b0",
            rationale="the block prompt was too terse",
            source="auto", failure_reason="delta=-0.050 below threshold",
            accepted=0, layer=0, diff_json='{"prompt":"new"}',
            per_criterion_json='{"c1":0.4}',
        )
    finally:
        conn.close()
    with TestClient(app) as c:
        yield c


def test_get_node_detail_returns_full_node(client_with_node):
    resp = client_with_node.get("/api/loops/L1/nodes/v1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "v1"
    assert body["strategy"] == "prompt-rewrite"
    assert body["target"] == "b0"
    assert body["accepted"] is False
    assert body["per_criterion_scores"] == {"c1": 0.4}
    assert body["diff_from_parent"] == {"prompt": "new"}


def test_get_node_404_unknown(client_with_node):
    resp = client_with_node.get("/api/loops/L1/nodes/not-a-real-node")
    assert resp.status_code == 404


def test_get_node_rejected_includes_failure_reason(client_with_node):
    body = client_with_node.get("/api/loops/L1/nodes/v1").json()
    assert body["failure_reason"] is not None
```

- [ ] **Step 2: Verify failure**

Run: `cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_node_detail.py -v`
Expected: 404.

- [ ] **Step 3: Append endpoint to `src/escalon/api/loops.py`**

```python
@router.get("/{loop_id}/nodes/{node_id}")
async def get_node(loop_id: str, node_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT * FROM lineage_nodes WHERE loop_id=? AND id=?",
            (loop_id, node_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="node not found")
        # Also pull worst 3 failing trace samples from traces table if any
        trace_rows = conn.execute(
            "SELECT input_json, output, trace_json, rubric_score FROM traces "
            "WHERE lineage_node_id=? ORDER BY rubric_score ASC LIMIT 3",
            (node_id,),
        ).fetchall()
        worst_traces = [
            {
                "input": json.loads(t["input_json"]),
                "output": t["output"],
                "rubric_score": t["rubric_score"],
            }
            for t in trace_rows
        ]
        return {
            "id": row["id"],
            "parent_id": row["parent_id"],
            "score": row["score"],
            "delta_from_parent": row["delta_from_parent"],
            "strategy": row["strategy"],
            "target": row["target"],
            "rationale": row["rationale"],
            "source": row["source"],
            "failure_reason": row["failure_reason"],
            "accepted": bool(row["accepted"]),
            "layer": row["layer"],
            "diff_from_parent": json.loads(row["diff_json"]),
            "per_criterion_scores": json.loads(row["per_criterion_json"]),
            "worst_traces": worst_traces,
        }
    finally:
        conn.close()
```

Ensure `import json` and `from fastapi import HTTPException` are already at top of file. If not, add.

- [ ] **Step 4: Verify + ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_node_detail.py -v
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/api/loops.py tests/loop/test_api_node_detail.py
git add src/escalon/api/loops.py tests/loop/test_api_node_detail.py
git commit -m "feat(api): GET /api/loops/{id}/nodes/{node_id} full detail + worst traces"
```

---

## Task 5: Backend — `POST /api/loops/{id}/start` (async task runner)

Kicks off `run_loop()` as a detached asyncio task so the HTTP request returns immediately with 202 while the loop runs in background.

**Files:**
- Create: `src/escalon/loop/background.py`
- Modify: `src/escalon/api/loops.py`
- Test: `tests/loop/test_api_start.py`

- [ ] **Step 1: Write failing test**

Create `tests/loop/test_api_start.py`:

```python
"""Tests for POST /api/loops/{id}/start. Spec §7.2."""

from __future__ import annotations

import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from escalon.api.loops import _conn
from escalon.api.main import create_app
from escalon.loop.storage import insert_loop


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_start_returns_202_for_known_loop(client):
    # Create a loop row directly (without starting)
    conn = _conn()
    try:
        insert_loop(conn, loop_id="L-start", agent_id="humor", mode="one_shot",
                    budget_json='{"max_iterations":1,"plateau_patience":null}',
                    continues_from_loop_id=None)
    finally:
        conn.close()

    resp = client.post("/api/loops/L-start/start")
    # 202 accepted (task spawned) OR 200 with started=true — allow either
    assert resp.status_code in (200, 202)
    body = resp.json()
    assert body.get("started") is True


def test_start_unknown_loop_404(client):
    resp = client.post("/api/loops/not-a-real-id/start")
    assert resp.status_code == 404
```

- [ ] **Step 2: Verify failure**

Run: `cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_start.py -v`
Expected: 404 on endpoint.

- [ ] **Step 3: Create `src/escalon/loop/background.py`**

```python
"""Detached background loop runner. Spec §5.2 (simple asyncio variant for v0)."""

from __future__ import annotations

import asyncio
import os
import sqlite3
from typing import Any

from ..agents.base import AgentSpec, Block, Trace
from ..api.models import Diagnosis, StrategyPick
from .config import AgentVersion, Budget, LoopConfig
from .engine import run_loop
from .storage import init_schema

_RUNNING_TASKS: dict[str, asyncio.Task] = {}


def is_running(loop_id: str) -> bool:
    task = _RUNNING_TASKS.get(loop_id)
    return task is not None and not task.done()


async def _fake_pipeline_for_demo(loop_id: str, db_path: str) -> None:
    """v0 background runner — uses mock eval/diagnose/pick/apply so loops run without real LLM keys.

    Real integration wiring (Layer 2 Task 19 integrations) is swapped in at Layer 7 hardening.
    For demo: this produces a realistic lineage tree using deterministic mock functions.
    """
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    # Read the stored loop config to reconstruct minimal LoopConfig.
    row = conn.execute("SELECT agent_id, mode, budget_json FROM loops WHERE id=?", (loop_id,)).fetchone()
    if row is None:
        conn.close()
        return
    import json
    budget = Budget(**json.loads(row["budget_json"]))

    # Minimal AgentSpec from registered agent_id
    spec = AgentSpec(
        agent_id=row["agent_id"],
        archetype="solo",
        task_description="demo",
        blocks=[Block(id="b0", name="main", prompt="placeholder", model="haiku")],
    )

    async def fake_eval(spec_in: AgentSpec, batch: list[dict]) -> tuple[list[Trace], float]:
        # Score improves slowly with prompt length, caps at 0.9
        score = min(0.45 + 0.04 * len(spec_in.blocks[0].prompt), 0.9)
        return [Trace(agent_id=spec_in.agent_id, input=r, final_output="x", score=score) for r in batch], score

    async def fake_diagnose(agent: AgentVersion, traces: list[Trace]) -> Diagnosis:
        return Diagnosis(failure_modes=[], block_blame=[], root_cause="demo")

    async def fake_pick(**kwargs) -> StrategyPick:
        return StrategyPick(
            strategy="prompt-rewrite", target="b0",
            expected_gain=0.05, rationale="demo iteration",
        )

    async def fake_apply(agent: AgentVersion, pick: StrategyPick, failure_examples: list[Trace], rubric: Any) -> AgentVersion:
        new_spec = agent.spec.with_block("b0", prompt=agent.spec.blocks[0].prompt + "+")
        return AgentVersion(
            id=f"{agent.id}+",
            spec=new_spec, score=0.0, layer=0,
        )

    cfg = LoopConfig(
        agent=AgentVersion(id=f"{loop_id}-root", spec=spec, score=0.0, layer=0),
        eval_batch=[{"input": f"demo-{i}"} for i in range(5)],
        rubric={"criteria": [{"name": "demo", "description": "d", "weight": 1.0}]},
        strategy_library=["prompt-rewrite"],
        mode=row["mode"],
        budget=budget,
    )
    try:
        await run_loop(
            cfg,
            eval_fn=fake_eval, diagnose_fn=fake_diagnose,
            meta_select_fn=fake_pick, apply_strategy_fn=fake_apply,
            conn=conn,
        )
    finally:
        conn.close()
        _RUNNING_TASKS.pop(loop_id, None)


def start_in_background(loop_id: str, db_path: str) -> bool:
    """Return True if started; False if already running."""
    if is_running(loop_id):
        return False
    task = asyncio.create_task(_fake_pipeline_for_demo(loop_id, db_path))
    _RUNNING_TASKS[loop_id] = task
    return True
```

- [ ] **Step 4: Append endpoint to `src/escalon/api/loops.py`**

```python
from ..loop.background import start_in_background, is_running


@router.post("/{loop_id}/start")
async def start_loop(loop_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM loops WHERE id=?", (loop_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
    finally:
        conn.close()

    db_path = os.environ.get("ESCALON_DB_PATH", "escalon.db")
    started = start_in_background(loop_id, db_path)
    return {"started": started, "already_running": not started and is_running(loop_id)}
```

- [ ] **Step 5: Verify + ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_start.py -v
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/escalon/loop/background.py src/escalon/api/loops.py tests/loop/test_api_start.py
git add src/escalon/loop/background.py src/escalon/api/loops.py tests/loop/test_api_start.py
git commit -m "feat(api): POST /api/loops/{id}/start async runner (mock pipeline)"
```

**Important:** This uses a MOCK pipeline (fake eval/diagnose/pick/apply). Real pipeline wiring (via integrations.py) swaps in at Layer 7 hardening. The demo gets realistic-looking trees without needing live LLM keys.

---

## Task 6: Frontend — Vite + React + TypeScript scaffold

Initialize `escalon-web/` directory with Vite, TypeScript, Tailwind v4.

**Files:**
- Create: `escalon-web/` directory with Vite project files

- [ ] **Step 1: Create directory and initialize Vite project**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
mkdir -p escalon-web
cd escalon-web

# Create package.json manually (skip npx create-vite to control exact deps)
cat > package.json <<'EOF'
{
  "name": "escalon-web",
  "private": true,
  "version": "0.0.1",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview",
    "lint": "tsc -b --noEmit"
  },
  "dependencies": {
    "@tanstack/react-query": "^5.56.0",
    "@xyflow/react": "^12.3.0",
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "react-router-dom": "^6.26.0",
    "zustand": "^4.5.5"
  },
  "devDependencies": {
    "@types/react": "^18.3.0",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.0",
    "autoprefixer": "^10.4.0",
    "postcss": "^8.4.0",
    "tailwindcss": "^4.0.0",
    "typescript": "~5.5.0",
    "vite": "^5.4.0"
  }
}
EOF
```

- [ ] **Step 2: Create config files**

Create `escalon-web/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "allowImportingTsExtensions": false,
    "noEmit": true,
    "paths": {
      "@/*": ["./src/*"]
    }
  },
  "include": ["src"]
}
```

Create `escalon-web/vite.config.ts`:

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src") },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
```

Create `escalon-web/postcss.config.js`:

```js
export default {
  plugins: {
    "@tailwindcss/postcss": {},
    autoprefixer: {},
  },
};
```

Create `escalon-web/tailwind.config.ts`:

```ts
import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--color-bg)",
        surface: "var(--color-surface)",
        border: "var(--color-border)",
        "text-primary": "var(--color-text-primary)",
        "text-secondary": "var(--color-text-secondary)",
        accent: "var(--color-accent)",
        "status-accepted": "var(--color-status-accepted)",
        "status-rejected": "var(--color-status-rejected)",
        "status-running": "var(--color-status-running)",
        "status-user": "var(--color-status-user)",
        "status-codegen": "var(--color-status-codegen)",
      },
      fontFamily: {
        mono: "var(--font-mono)",
        sans: "var(--font-sans)",
      },
    },
  },
  plugins: [],
} satisfies Config;
```

Create `escalon-web/.env.development`:

```
VITE_API_BASE=/api
```

Create `escalon-web/.env.example`:

```
VITE_API_BASE=/api
```

Create `escalon-web/index.html`:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>escalon</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 3: Install dependencies**

```bash
cd /Users/jollenshoulddai/Desktop/escalon/escalon-web && npm install
```

Expected: installs without errors. May take 30-60s.

- [ ] **Step 4: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/package.json escalon-web/tsconfig.json escalon-web/vite.config.ts escalon-web/postcss.config.js escalon-web/tailwind.config.ts escalon-web/.env.example escalon-web/.env.development escalon-web/index.html
# Don't commit node_modules or package-lock if .gitignore doesn't cover them
git commit -m "feat(web): scaffold Vite + React + TypeScript + Tailwind v4"
```

Update root `.gitignore` (if not already present):

```bash
cd /Users/jollenshoulddai/Desktop/escalon
grep -q "node_modules" .gitignore || echo "node_modules/" >> .gitignore
grep -q "escalon-web/dist" .gitignore || echo "escalon-web/dist/" >> .gitignore
grep -q ".env.development" .gitignore || echo "escalon-web/.env.development" >> .gitignore
git add .gitignore
git commit -m "chore: gitignore node_modules + web build artifacts"
```

---

## Task 7: Frontend — Design tokens CSS + global styles

Modal-inspired dark theme via CSS variables.

**Files:**
- Create: `escalon-web/src/design-system/tokens.css`
- Create: `escalon-web/src/design-system/global.css`

- [ ] **Step 1: Create `escalon-web/src/design-system/tokens.css`**

```css
:root {
  /* Colors — Modal-inspired, adjusted for escalon */
  --color-bg: #0e0e0e;
  --color-surface: #161615;
  --color-surface-hover: #1d1d1c;
  --color-border: #262624;
  --color-text-primary: #f5f5f4;
  --color-text-secondary: #a3a3a0;
  --color-text-muted: #71717a;

  /* Accent — adjusted from Modal's green to avoid visual-identity overlap */
  --color-accent: #7aff7a;
  --color-accent-fg: #0a0a0a;

  /* Status colors */
  --color-status-accepted: #7aff7a;
  --color-status-rejected: #ff5c5c;
  --color-status-running: #ffa657;
  --color-status-user: #c57aff;
  --color-status-codegen: #ffa657;
  --color-regression: #ff9d42;

  /* Typography */
  --font-mono: "JetBrains Mono", "IBM Plex Mono", ui-monospace, monospace;
  --font-sans: "Inter", ui-sans-serif, system-ui, sans-serif;

  /* Layout */
  --sidebar-w: 240px;
  --header-h: 56px;
  --node-detail-w: 420px;
  --right-rail-w: 320px;

  /* Spacing (Tailwind-compatible) */
  --space-xs: 4px;
  --space-sm: 8px;
  --space-md: 16px;
  --space-lg: 24px;
  --space-xl: 32px;
  --space-2xl: 48px;

  /* Shadows — minimal */
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.3);
  --shadow-md: 0 4px 12px rgba(0, 0, 0, 0.4);

  /* Transitions */
  --transition-fast: 120ms ease-out;
  --transition-base: 200ms ease-out;
}
```

- [ ] **Step 2: Create `escalon-web/src/design-system/global.css`**

```css
@import "./tokens.css";
@import "tailwindcss";

html, body, #root {
  margin: 0;
  padding: 0;
  height: 100%;
  background: var(--color-bg);
  color: var(--color-text-primary);
  font-family: var(--font-sans);
  font-size: 14px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}

code, pre, .mono {
  font-family: var(--font-mono);
}

/* Status dot helper — used across tree nodes, event log, sidebar, list rows */
.status-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-text-secondary);
  margin-right: 6px;
  vertical-align: middle;
}

.status-dot.accepted { background: var(--color-status-accepted); }
.status-dot.rejected { background: var(--color-status-rejected); }
.status-dot.running  { background: var(--color-status-running); }
.status-dot.user     { background: var(--color-status-user); }
.status-dot.codegen  { background: var(--color-status-codegen); }
.status-dot.regression { background: var(--color-regression); }
.status-dot.halted   { background: var(--color-text-muted); }

/* Scrollbar theming */
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: var(--color-bg); }
::-webkit-scrollbar-thumb { background: var(--color-border); border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: var(--color-text-muted); }
```

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/src/design-system/tokens.css escalon-web/src/design-system/global.css
git commit -m "feat(web): design tokens + global styles (Modal-inspired)"
```

---

## Task 8: Frontend — TypeScript types (mirror backend)

**Files:**
- Create: `escalon-web/src/lib/types.ts`

- [ ] **Step 1: Create `escalon-web/src/lib/types.ts`**

```typescript
/**
 * TypeScript types mirroring backend pydantic models.
 * Hand-maintained — keep in sync with src/escalon/api/models.py and src/escalon/loop/*.py
 */

export type Archetype =
  | "solo"
  | "multi-agent"
  | "tool-heavy"
  | "rag-heavy"
  | "hybrid";

export interface Block {
  id: string;
  name: string;
  prompt: string;
  model: string;
  max_tokens: number;
  temperature: number;
  meta: Record<string, unknown>;
}

export interface AgentSpec {
  agent_id: string;
  archetype: Archetype;
  task_description: string;
  blocks: Block[];
  tools: string[];
  meta: Record<string, unknown>;
}

export interface AgentVersion {
  id: string;
  spec: AgentSpec;
  score: number;
  layer: number;
  arch_profile: Record<string, unknown> | null;
}

export interface Budget {
  max_iterations: number | null;
  max_cost_usd: number | null;
  max_wall_seconds: number | null;
  plateau_patience: number | null;
}

export interface LoopConfig {
  agent: AgentVersion;
  eval_batch: Array<Record<string, unknown>>;
  rubric: {
    criteria: Array<{ name: string; description: string; weight: number }>;
  };
  strategy_library: string[];
  mode: "one_shot" | "continuous";
  budget: Budget;
  accept_threshold?: number;
}

export interface LineageNode {
  id: string;
  parent_id: string | null;
  score: number;
  delta_from_parent: number;
  strategy: string;
  target: string;
  rationale: string;
  source: "auto" | "user" | "root";
  failure_reason: string | null;
  accepted: boolean;
  layer: number;
  per_criterion_scores: Record<string, number>;
  diff_from_parent?: Record<string, unknown>;
}

export interface LineageTree {
  loop_id: string;
  nodes: LineageNode[];
}

export interface NodeDetail extends LineageNode {
  diff_from_parent: Record<string, unknown>;
  worst_traces: Array<{
    input: Record<string, unknown>;
    output: string | null;
    rubric_score: number | null;
  }>;
}

export type EventKind =
  | "baseline_scored"
  | "iteration_start"
  | "diagnosis_done"
  | "strategy_picked"
  | "variant_built"
  | "variant_build_failed"
  | "variant_scored"
  | "variant_accepted"
  | "variant_rejected"
  | "layer_advanced"
  | "user_directive"
  | "failure_logged"
  | "evaluator_degraded"
  | "regression_detected"
  | "loop_paused";

export interface LoopEvent {
  sequence_id: number;
  ts: string;
  kind: EventKind;
  data: Record<string, unknown>;
}

export type LoopStatus = "running" | "plateau" | "halted" | "error";

export interface LoopListEntry {
  id: string;
  name: string | null;
  agent_archetype: Archetype;
  status: LoopStatus;
  baseline_score: number;
  best_score: number;
  delta: number;
  layers: number;
  iters: number;
  started_at: string;
  halt_reason: string | null;
  score_by_layer: number[];
}

export interface ReferenceAgent {
  agent_id: string;
  archetype: Archetype;
  task_description: string;
  default_eval_batch: Array<Record<string, unknown>>;
}

export interface DatasetMatch {
  dataset_id: string;
  name: string;
  source: string;
  n_samples: number;
  confidence: number;
}

export interface UserDirective {
  id?: string;
  kind: "try_strategy" | "retry_node" | "custom_strategy" | "halt";
  strategy?: string | null;
  target?: string | null;
  from_node?: string | null;
  custom_code?: string | null;
  nl_instruction?: string | null;
}
```

- [ ] **Step 2: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/src/lib/types.ts
git commit -m "feat(web): TypeScript types mirroring backend models"
```

---

## Task 9: Frontend — API client

**Files:**
- Create: `escalon-web/src/lib/api.ts`
- Create: `escalon-web/src/lib/queryClient.ts`

- [ ] **Step 1: Create `escalon-web/src/lib/api.ts`**

```typescript
import type {
  DatasetMatch,
  LineageTree,
  LoopConfig,
  LoopListEntry,
  LoopStatus,
  NodeDetail,
  ReferenceAgent,
  UserDirective,
} from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "/api";

async function req<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${detail}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  listLoops: (params?: { limit?: number; status?: LoopStatus }) => {
    const q = new URLSearchParams();
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.status) q.set("status", params.status);
    return req<{ loops: LoopListEntry[] }>(`/loops?${q}`);
  },

  createLoop: (cfg: LoopConfig) =>
    req<{ loop_id: string }>("/loops", {
      method: "POST",
      body: JSON.stringify(cfg),
    }),

  startLoop: (loopId: string) =>
    req<{ started: boolean; already_running: boolean }>(
      `/loops/${loopId}/start`,
      { method: "POST" },
    ),

  getTree: (loopId: string) =>
    req<LineageTree>(`/loops/${loopId}/tree`),

  getNode: (loopId: string, nodeId: string) =>
    req<NodeDetail>(`/loops/${loopId}/nodes/${nodeId}`),

  getResult: (loopId: string) =>
    req<{
      loop_id: string;
      halt_reason: string | null;
      halted_at: string | null;
      current_best: Record<string, unknown> | null;
    }>(`/loops/${loopId}/result`),

  pause: (loopId: string) =>
    req<{ paused: boolean }>(`/loops/${loopId}/pause`, { method: "POST" }),

  resume: (loopId: string) =>
    req<{ resumed: boolean }>(`/loops/${loopId}/resume`, { method: "POST" }),

  halt: (loopId: string) =>
    req<{ halted: boolean }>(`/loops/${loopId}/halt`, { method: "POST" }),

  submitDirective: (loopId: string, directive: UserDirective) =>
    req<{ accepted: boolean; queue_position: number }>(
      `/loops/${loopId}/directives`,
      { method: "POST", body: JSON.stringify(directive) },
    ),

  listReferenceAgents: () =>
    req<{ agents: ReferenceAgent[] }>("/reference-agents"),

  matchDatasets: (task: string) => {
    const q = new URLSearchParams({ task });
    return req<{ matches: DatasetMatch[] }>(`/datasets/match?${q}`);
  },
};
```

- [ ] **Step 2: Create `escalon-web/src/lib/queryClient.ts`**

```typescript
import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});
```

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/src/lib/api.ts escalon-web/src/lib/queryClient.ts
git commit -m "feat(web): API client + react-query setup"
```

---

## Task 10: Frontend — SSE manager

**Files:**
- Create: `escalon-web/src/lib/sse.ts`

- [ ] **Step 1: Create `escalon-web/src/lib/sse.ts`**

```typescript
import { useEffect, useRef } from "react";
import type { LoopEvent } from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "/api";

/**
 * Subscribe to SSE event stream for a loop. Resumes from lastSeq on reconnect.
 * Returns cleanup function.
 */
export function subscribeLoopEvents(
  loopId: string,
  onEvent: (event: LoopEvent) => void,
  initialSince = 0,
): () => void {
  let es: EventSource | null = null;
  let lastSeq = initialSince;
  let stopped = false;
  let retryMs = 1000;

  function connect() {
    if (stopped) return;
    const url = `${BASE}/loops/${loopId}/events?since=${lastSeq}&replay_only=0`;
    es = new EventSource(url);

    es.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data) as LoopEvent & { sequence_id: number };
        lastSeq = Math.max(lastSeq, data.sequence_id);
        onEvent(data);
        retryMs = 1000;
      } catch (e) {
        console.warn("SSE parse error", e);
      }
    };

    // @ts-expect-error — addEventListener typing for named events on EventSource
    // Named events (kind-based) come through as msg.type = kind, same parsed data.
    es.addEventListener = es.addEventListener.bind(es);

    es.onerror = () => {
      es?.close();
      es = null;
      if (stopped) return;
      setTimeout(connect, retryMs);
      retryMs = Math.min(retryMs * 2, 30_000);
    };
  }

  connect();

  return () => {
    stopped = true;
    es?.close();
  };
}

/** React hook wrapper around `subscribeLoopEvents`. */
export function useLoopEvents(
  loopId: string | null,
  onEvent: (event: LoopEvent) => void,
  initialSince = 0,
): void {
  const handlerRef = useRef(onEvent);
  handlerRef.current = onEvent;

  useEffect(() => {
    if (!loopId) return;
    const cleanup = subscribeLoopEvents(
      loopId,
      (ev) => handlerRef.current(ev),
      initialSince,
    );
    return cleanup;
  }, [loopId, initialSince]);
}
```

**Note on SSE event kinds:** the backend emits `event: <kind>\ndata: {...}` — the browser `EventSource` default `onmessage` only fires for unnamed events. To capture named events, we'd use `es.addEventListener(kind, handler)` per kind. For v0 simplicity, the backend's `/events` endpoint JSON-serializes the kind inside `data`, so `onmessage` fires and we parse `data.kind`. If your backend emits named-only events, add a loop that registers listeners for every known kind.

**Refactor backend if needed:** in Task 17 of Layer 2 plan, the SSE stream emits `{"event": e["kind"], "data": json.dumps(...)}`. `sse-starlette` interprets `event` as the named event. For the frontend to consume via `onmessage`, consider EITHER:
- A: Frontend adds `es.addEventListener(kind, ...)` for each kind in EVENT_KINDS
- B: Backend emits only unnamed events (no `event:` line), with kind inside the data

Pick B for simplicity. Modify `src/escalon/api/loops.py` stream_events:

```python
# Yield unnamed event with kind inside data:
yield {
    "data": json.dumps({
        "sequence_id": e["sequence_id"],
        "ts": e["ts"],
        "kind": e["kind"],
        **e["data"],
    }),
}
# (remove "event": e["kind"])
```

Update existing SSE tests if this breaks them. Run `uv run pytest tests/loop/test_api_sse.py` to confirm.

- [ ] **Step 2: Refactor backend SSE to emit unnamed events**

Open `src/escalon/api/loops.py`. Find the SSE stream function. Change the yielded dict to drop the `"event"` key:

```python
yield {
    "data": json.dumps({
        "sequence_id": e["sequence_id"],
        "ts": e["ts"],
        "kind": e["kind"],
        **e["data"],
    }),
}
```

- [ ] **Step 3: Update SSE test assertion**

Open `tests/loop/test_api_sse.py`. Tests check `assert "event: iteration_start" in text`. Change to:

```python
assert '"kind": "iteration_start"' in text
```

for both tests.

- [ ] **Step 4: Verify backend still works**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_api_sse.py -v
```
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/src/lib/sse.ts src/escalon/api/loops.py tests/loop/test_api_sse.py
git commit -m "feat(web+api): SSE manager + backend emits unnamed events with kind in data"
```

---

## Task 11: Frontend — Zustand store

**Files:**
- Create: `escalon-web/src/store/useLoopStore.ts`

- [ ] **Step 1: Create `escalon-web/src/store/useLoopStore.ts`**

```typescript
import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { LoopConfig } from "../lib/types";

interface LoopStore {
  wizardDraft: Partial<LoopConfig>;
  setWizardDraft: (patch: Partial<LoopConfig>) => void;
  clearWizardDraft: () => void;

  selectedNodeId: string | null;
  setSelectedNodeId: (id: string | null) => void;

  eventCursors: Record<string, number>;
  setEventCursor: (loopId: string, seq: number) => void;
}

export const useLoopStore = create<LoopStore>()(
  persist(
    (set) => ({
      wizardDraft: {},
      setWizardDraft: (patch) =>
        set((s) => ({ wizardDraft: { ...s.wizardDraft, ...patch } })),
      clearWizardDraft: () => set({ wizardDraft: {} }),

      selectedNodeId: null,
      setSelectedNodeId: (id) => set({ selectedNodeId: id }),

      eventCursors: {},
      setEventCursor: (loopId, seq) =>
        set((s) => ({ eventCursors: { ...s.eventCursors, [loopId]: seq } })),
    }),
    {
      name: "escalon-loop-store",
      partialize: (s) => ({
        wizardDraft: s.wizardDraft,
        eventCursors: s.eventCursors,
      }),
    },
  ),
);
```

- [ ] **Step 2: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/src/store/useLoopStore.ts
git commit -m "feat(web): zustand store for wizard draft + selected node + event cursors"
```

---

## Task 12: Frontend — Router + route stubs

`App.tsx` wires React Router. Each route is a minimal stub that Claude Design will fill.

**Files:**
- Create: `escalon-web/src/main.tsx`
- Create: `escalon-web/src/App.tsx`
- Create: `escalon-web/src/routes/LoopList.tsx`
- Create: `escalon-web/src/routes/LoopViewer.tsx`
- Create: `escalon-web/src/routes/NewLoop.tsx`

- [ ] **Step 1: Create `escalon-web/src/main.tsx`**

```tsx
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import App from "./App";
import { queryClient } from "./lib/queryClient";
import "./design-system/global.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
```

- [ ] **Step 2: Create `escalon-web/src/App.tsx`**

```tsx
import { Navigate, Route, Routes } from "react-router-dom";
import { Sidebar } from "./components/Sidebar";
import LoopList from "./routes/LoopList";
import LoopViewer from "./routes/LoopViewer";
import NewLoop from "./routes/NewLoop";

export default function App() {
  return (
    <div className="flex h-screen w-screen">
      <Sidebar />
      <main className="flex-1 flex flex-col overflow-hidden">
        <Routes>
          <Route path="/" element={<LoopList />} />
          <Route path="/new" element={<NewLoop />} />
          <Route path="/loops/:loopId" element={<LoopViewer />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
```

- [ ] **Step 3: Create route stubs — `escalon-web/src/routes/LoopList.tsx`**

```tsx
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { LoopListEntry } from "../lib/types";

/**
 * TODO(claude-design): Render dense table with columns:
 *   name | agent | status dot | baseline → best | Δ | layers | iters | started | sparkline
 * Row click → navigate(`/loops/${loop.id}`)
 * Filter chips above table: all | running | halted | plateau
 * Empty state: centered message + "Start your first" CTA linking to /new
 *
 * Data source: `loops` below.
 * Types: LoopListEntry (src/lib/types.ts)
 * Sparkline component: src/components/Sparkline.tsx (renders score_by_layer as SVG polyline)
 */
export default function LoopList() {
  const { data, isLoading } = useQuery({
    queryKey: ["loops"],
    queryFn: () => api.listLoops({ limit: 50 }),
    refetchInterval: 5000,
  });

  const loops: LoopListEntry[] = data?.loops ?? [];

  return (
    <div className="p-6">
      <h1 className="font-mono text-2xl mb-4">loops</h1>
      {isLoading && <p className="text-text-secondary">loading…</p>}
      {!isLoading && loops.length === 0 && (
        <p className="text-text-secondary">
          No loops yet. <a href="/new" className="text-accent underline">Start your first →</a>
        </p>
      )}
      {!isLoading && loops.length > 0 && (
        <pre className="font-mono text-xs text-text-secondary">
          {JSON.stringify(loops, null, 2)}
        </pre>
      )}
    </div>
  );
}
```

- [ ] **Step 4: Create `escalon-web/src/routes/LoopViewer.tsx`**

```tsx
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useLoopEvents } from "../lib/sse";
import { useLoopStore } from "../store/useLoopStore";
import type { LineageNode, LoopEvent } from "../lib/types";

/**
 * TODO(claude-design): Main viewer layout.
 * Left/center (~70% width): <LineageTree nodes={tree.nodes} onNodeClick={setSelectedNodeId} />
 * Right rail (~30%, min 320px): stacked
 *   - <EventLog events={events} />
 *   - <CurrentBestCard node={bestNode} />
 *   - <DirectiveForm loopId={loopId} onSubmit={submitDirective} />
 * When selectedNodeId != null: <NodeDetailPanel nodeId={selectedNodeId} /> slides over right rail
 * Header shows loop metadata + pause/halt buttons
 *
 * Data sources: tree (react-query), events (SSE via useLoopEvents)
 * Types: LineageNode, LoopEvent, NodeDetail (src/lib/types.ts)
 */
export default function LoopViewer() {
  const { loopId = "" } = useParams<{ loopId: string }>();
  const selectedNodeId = useLoopStore((s) => s.selectedNodeId);
  const setSelectedNodeId = useLoopStore((s) => s.setSelectedNodeId);
  const eventCursors = useLoopStore((s) => s.eventCursors);
  const setEventCursor = useLoopStore((s) => s.setEventCursor);

  const [events, setEvents] = useState<LoopEvent[]>([]);

  const { data: tree } = useQuery({
    queryKey: ["tree", loopId],
    queryFn: () => api.getTree(loopId),
    refetchInterval: 3000,
  });

  useLoopEvents(
    loopId,
    (ev) => {
      setEvents((prev) => [...prev, ev]);
      setEventCursor(loopId, ev.sequence_id);
    },
    eventCursors[loopId] ?? 0,
  );

  const bestNode: LineageNode | null =
    tree?.nodes.filter((n) => n.accepted).sort((a, b) => b.layer - a.layer)[0] ?? null;

  return (
    <div className="flex h-full">
      <section className="flex-1 overflow-hidden p-6">
        <h1 className="font-mono text-xl mb-4">{loopId}</h1>
        <pre className="font-mono text-xs text-text-secondary">
          {JSON.stringify({ tree_nodes: tree?.nodes.length, events: events.length, bestNode }, null, 2)}
        </pre>
      </section>
      <aside className="w-[320px] border-l border-border p-4">
        <p className="text-xs uppercase tracking-wider text-text-secondary mb-2">events</p>
        <pre className="font-mono text-xs text-text-secondary h-48 overflow-auto">
          {events.slice(-20).map((e) => `${e.kind} #${e.sequence_id}\n`).join("")}
        </pre>
      </aside>
    </div>
  );
}
```

- [ ] **Step 5: Create `escalon-web/src/routes/NewLoop.tsx`**

```tsx
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useLoopStore } from "../store/useLoopStore";

/**
 * TODO(claude-design): 3-step wizard.
 * Step 1: Agent picker — radio: "Pick reference" | "Paste code" | "Upload" | "Describe only (Layer 5)"
 *   If "Pick reference": fetch GET /api/reference-agents, show dropdown. On select, populate task_description.
 *   If "Paste code": textarea (mono, min 300px h).
 * Step 2: Eval data — call GET /api/datasets/match?task=X, suggest matches.
 *   If no match, N=5 input rows {input, ideal_output}. Add-row button. Max 20.
 * Step 3: Budget — preset radio: quick/standard/deep/continuous. Custom override toggle.
 *   Review card. Submit → api.createLoop(cfg) → api.startLoop(loopId) → navigate(`/loops/${loopId}`).
 *
 * Store wizard state in useLoopStore.wizardDraft (persisted to localStorage).
 * Types: LoopConfig, ReferenceAgent, DatasetMatch (src/lib/types.ts)
 */
export default function NewLoop() {
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const wizardDraft = useLoopStore((s) => s.wizardDraft);
  const navigate = useNavigate();

  return (
    <div className="p-6 max-w-2xl mx-auto">
      <h1 className="font-mono text-xl mb-2">new loop</h1>
      <p className="text-xs uppercase tracking-wider text-text-secondary mb-6">
        step {step} of 3
      </p>
      <div className="border border-border bg-surface rounded p-6">
        <p className="text-text-secondary">Wizard step {step} — implement me (Claude Design).</p>
        <pre className="font-mono text-xs text-text-secondary mt-4">
          {JSON.stringify(wizardDraft, null, 2)}
        </pre>
      </div>
      <div className="flex gap-2 mt-6">
        {step > 1 && (
          <button
            onClick={() => setStep((s) => (s - 1) as 1 | 2 | 3)}
            className="px-4 py-2 border border-border rounded hover:bg-surface-hover"
          >
            back
          </button>
        )}
        {step < 3 ? (
          <button
            onClick={() => setStep((s) => (s + 1) as 1 | 2 | 3)}
            className="px-4 py-2 bg-accent text-[color:var(--color-accent-fg)] rounded"
          >
            next →
          </button>
        ) : (
          <button
            onClick={() => navigate("/")}
            className="px-4 py-2 bg-accent text-[color:var(--color-accent-fg)] rounded"
          >
            start loop
          </button>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 6: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/src/main.tsx escalon-web/src/App.tsx escalon-web/src/routes/
git commit -m "feat(web): router + route stubs with data wiring for Claude Design"
```

---

## Task 13: Frontend — Component stubs

Each component exports a typed React component with minimal scaffolding + TODO comment for Claude Design. Props interfaces are locked so Claude Design can't break the contract.

**Files:**
- Create: `escalon-web/src/components/Sidebar.tsx`
- Create: `escalon-web/src/components/Header.tsx`
- Create: `escalon-web/src/components/LineageTree.tsx`
- Create: `escalon-web/src/components/NodeDetailPanel.tsx`
- Create: `escalon-web/src/components/EventLog.tsx`
- Create: `escalon-web/src/components/CurrentBestCard.tsx`
- Create: `escalon-web/src/components/DirectiveForm.tsx`
- Create: `escalon-web/src/components/Sparkline.tsx`
- Create: `escalon-web/src/components/wizard/Step1Agent.tsx`
- Create: `escalon-web/src/components/wizard/Step2EvalData.tsx`
- Create: `escalon-web/src/components/wizard/Step3Budget.tsx`

- [ ] **Step 1: Create `escalon-web/src/components/Sidebar.tsx`**

```tsx
import { Link, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { LoopListEntry } from "../lib/types";

/**
 * TODO(claude-design): Sidebar per spec §3.
 * - Logo + tagline at top
 * - "+ New Loop" primary button → /new
 * - "Recent" section header (11px uppercase tracking-wider)
 * - Up to 5 most recent loops from `recent`
 *   - Each row: status dot + name + iter+delta secondary line
 *   - Active loop (matches current URL) gets left border accent
 * - "view all →" link → /
 * Width: 240px fixed. Full height.
 */
export function Sidebar() {
  const location = useLocation();
  const { data } = useQuery({
    queryKey: ["loops", "sidebar"],
    queryFn: () => api.listLoops({ limit: 5 }),
    refetchInterval: 5000,
  });
  const recent: LoopListEntry[] = data?.loops ?? [];

  return (
    <nav className="w-[var(--sidebar-w)] h-full flex flex-col border-r border-border bg-bg p-4">
      <div className="mb-6">
        <h2 className="font-mono text-lg font-semibold">escalon</h2>
        <p className="text-[11px] uppercase tracking-wider text-text-secondary">
          autoresearch for agents
        </p>
      </div>
      <Link
        to="/new"
        className="block text-center py-2 rounded bg-accent text-[color:var(--color-accent-fg)] font-medium mb-6"
      >
        + new loop
      </Link>
      <p className="text-[11px] uppercase tracking-wider text-text-secondary mb-2">
        recent
      </p>
      <ul className="flex-1 overflow-auto space-y-1">
        {recent.map((l) => {
          const active = location.pathname === `/loops/${l.id}`;
          return (
            <li key={l.id}>
              <Link
                to={`/loops/${l.id}`}
                className={`block px-2 py-2 rounded hover:bg-surface-hover text-sm ${active ? "border-l-2 border-accent" : ""}`}
              >
                <span className={`status-dot ${l.status}`} />
                <span className="font-mono">{l.id.slice(0, 10)}</span>
                <span className="block text-[11px] text-text-secondary ml-3.5">
                  iter {l.iters} · {l.delta >= 0 ? "+" : ""}{l.delta.toFixed(2)}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      <Link to="/" className="text-xs text-accent mt-2">view all →</Link>
    </nav>
  );
}
```

- [ ] **Step 2: Create remaining component stubs**

`escalon-web/src/components/Header.tsx`:

```tsx
/**
 * TODO(claude-design): Per-route header bar (56px h).
 * On /loops/:id: loop name (mono), iter/cost/wall-time pipe-separated, status dot, [pause][halt] buttons (disabled in v0)
 * On /: title "loops" + filter chips
 * On /new: title "new loop" + "step X of 3" indicator
 *
 * Consumes route via useParams / useLocation.
 */
export function Header(): JSX.Element {
  return <div className="h-[var(--header-h)] border-b border-border px-6 flex items-center" />;
}
```

`escalon-web/src/components/LineageTree.tsx`:

```tsx
import { ReactFlow, Background, Controls } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { LineageNode } from "../lib/types";

interface LineageTreeProps {
  nodes: LineageNode[];
  selectedNodeId: string | null;
  onNodeClick: (nodeId: string) => void;
}

/**
 * TODO(claude-design): React Flow tree per spec §6.1.
 * - Top-down layout (root at top, y increases downward with layer)
 * - Accepted spine: thick bright accent-green edges
 * - Rejected siblings: thin muted edges
 * - Custom node component: 140×52 box with status dot + id + strategy + delta + score
 * - Node fill varies by source: auto=default, user=status-user, codegen=status-codegen
 * - Selected node: glow / brighter border
 * - Layout algorithm: assign x by sibling index within layer, y by layer number * 80px
 * - Fit-to-view on mount; auto-pan to newest accepted node
 *
 * Uses @xyflow/react. See https://reactflow.dev for node/edge data model.
 */
export function LineageTree({ nodes, selectedNodeId, onNodeClick }: LineageTreeProps) {
  // Placeholder — render as flat list until Claude Design fills in React Flow rendering
  const rfNodes = nodes.map((n, idx) => ({
    id: n.id,
    position: { x: (idx % 5) * 170, y: n.layer * 80 },
    data: { label: `${n.id} ${n.strategy || "root"}` },
    style: {
      background: n.accepted ? "var(--color-surface)" : "var(--color-surface)",
      border: `1px solid ${n.accepted ? "var(--color-accent)" : "var(--color-border)"}`,
      color: "var(--color-text-primary)",
      fontFamily: "var(--font-mono)",
      fontSize: 11,
      padding: 8,
      borderRadius: 4,
      width: 140,
    },
  }));
  const rfEdges = nodes
    .filter((n) => n.parent_id)
    .map((n) => ({
      id: `${n.parent_id}-${n.id}`,
      source: n.parent_id!,
      target: n.id,
      style: { stroke: n.accepted ? "var(--color-accent)" : "var(--color-border)" },
    }));

  return (
    <div className="w-full h-full">
      <ReactFlow
        nodes={rfNodes}
        edges={rfEdges}
        onNodeClick={(_, node) => onNodeClick(node.id)}
        fitView
      >
        <Background color="#262624" />
        <Controls />
      </ReactFlow>
    </div>
  );
}
```

`escalon-web/src/components/NodeDetailPanel.tsx`:

```tsx
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

interface NodeDetailPanelProps {
  loopId: string;
  nodeId: string | null;
  onClose: () => void;
}

/**
 * TODO(claude-design): Slide-in panel per spec §6.3.
 * - 420px wide, overlays right rail, slides from right
 * - ESC key or × button closes
 * - Sections: strategy/target/layer/source meta • delta/score/per-criterion • rationale • diff vs parent • worst failing examples (rejected only) • retry CTA
 * - Regression nodes: orange banner at top
 *
 * Fetches detail via api.getNode(loopId, nodeId)
 */
export function NodeDetailPanel({ loopId, nodeId, onClose }: NodeDetailPanelProps) {
  const { data: node } = useQuery({
    queryKey: ["node", loopId, nodeId],
    queryFn: () => (nodeId ? api.getNode(loopId, nodeId) : Promise.resolve(null)),
    enabled: Boolean(nodeId),
  });

  if (!nodeId) return null;

  return (
    <aside className="fixed right-0 top-0 h-full w-[var(--node-detail-w)] bg-surface border-l border-border p-6 overflow-auto z-10">
      <div className="flex justify-between mb-4">
        <h3 className="font-mono text-base">{nodeId}</h3>
        <button onClick={onClose} className="text-text-secondary hover:text-text-primary">×</button>
      </div>
      <pre className="font-mono text-xs text-text-secondary">
        {JSON.stringify(node, null, 2)}
      </pre>
    </aside>
  );
}
```

`escalon-web/src/components/EventLog.tsx`:

```tsx
import type { LoopEvent } from "../lib/types";

interface EventLogProps {
  events: LoopEvent[];
}

/**
 * TODO(claude-design): Live event stream per spec §6.2 (top panel).
 * - Mono font, single line per event: "HH:MM:SS ● kind summary"
 * - Color by event kind (accepted=green, rejected=red, regression=orange, etc.)
 * - Auto-scroll to bottom unless user scrolled up
 * - Max height ~40% of right rail
 */
export function EventLog({ events }: EventLogProps) {
  return (
    <div className="font-mono text-xs">
      {events.slice(-50).map((e) => (
        <div key={`${e.sequence_id}`} className="py-0.5">
          <span className="text-text-secondary">{e.ts.slice(11, 19)}</span>{" "}
          <span>{e.kind}</span>
        </div>
      ))}
    </div>
  );
}
```

`escalon-web/src/components/CurrentBestCard.tsx`:

```tsx
import type { LineageNode } from "../lib/types";

interface CurrentBestCardProps {
  node: LineageNode | null;
  baselineScore: number;
  onOpenDetail: (nodeId: string) => void;
}

/**
 * TODO(claude-design): Current-best summary per spec §6.2 (middle panel).
 * Shows: version id, layer, score, delta-from-baseline, strategy
 * "view full diff" link → opens NodeDetailPanel for this version
 */
export function CurrentBestCard({ node, baselineScore, onOpenDetail }: CurrentBestCardProps) {
  if (!node) return null;
  const delta = node.score - baselineScore;
  return (
    <div className="text-xs">
      <p className="font-mono">{node.id} · layer {node.layer}</p>
      <p className="text-text-secondary">
        score {node.score.toFixed(2)} ({delta >= 0 ? "+" : ""}{delta.toFixed(2)})
      </p>
      <p className="text-text-secondary">strategy: {node.strategy}</p>
      <button
        onClick={() => onOpenDetail(node.id)}
        className="text-accent mt-1"
      >
        view full diff →
      </button>
    </div>
  );
}
```

`escalon-web/src/components/DirectiveForm.tsx`:

```tsx
import { useState } from "react";
import type { UserDirective } from "../lib/types";

interface DirectiveFormProps {
  loopId: string;
  strategies: string[];
  targets: string[];
  onSubmit: (directive: UserDirective) => Promise<void>;
}

/**
 * TODO(claude-design): Propose-strategy form per spec §6.2 (bottom panel).
 * Fields: strategy dropdown, target block dropdown, optional rationale textarea
 * Submit → api.submitDirective(loopId, {kind: "try_strategy", strategy, target, nl_instruction})
 * After submit: toast "queued" + clear form
 * Note: backend directive endpoint may return 501 in v0 — handle gracefully.
 */
export function DirectiveForm({ strategies, targets, onSubmit }: DirectiveFormProps) {
  const [strategy, setStrategy] = useState("");
  const [target, setTarget] = useState("");

  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        await onSubmit({ kind: "try_strategy", strategy, target });
      }}
      className="text-xs space-y-2"
    >
      <select
        value={strategy}
        onChange={(e) => setStrategy(e.target.value)}
        className="w-full bg-bg border border-border rounded px-2 py-1 font-mono"
      >
        <option value="">strategy…</option>
        {strategies.map((s) => <option key={s} value={s}>{s}</option>)}
      </select>
      <select
        value={target}
        onChange={(e) => setTarget(e.target.value)}
        className="w-full bg-bg border border-border rounded px-2 py-1 font-mono"
      >
        <option value="">target…</option>
        {targets.map((t) => <option key={t} value={t}>{t}</option>)}
      </select>
      <button
        type="submit"
        className="w-full py-1.5 bg-accent text-[color:var(--color-accent-fg)] rounded"
        disabled={!strategy || !target}
      >
        submit directive
      </button>
    </form>
  );
}
```

`escalon-web/src/components/Sparkline.tsx`:

```tsx
interface SparklineProps {
  values: number[];
  width?: number;
  height?: number;
}

/**
 * TODO(claude-design): Tiny SVG polyline for loop-list sparkline.
 * - Normalize values to [0,1] within the spark's range
 * - Stroke color: accent if last > first (improving), otherwise muted
 */
export function Sparkline({ values, width = 80, height = 20 }: SparklineProps) {
  if (values.length < 2) return <svg width={width} height={height} />;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const pts = values.map((v, i) => {
    const x = (i / (values.length - 1)) * width;
    const y = height - ((v - min) / range) * height;
    return `${x},${y}`;
  }).join(" ");
  const improving = values[values.length - 1] > values[0];
  return (
    <svg width={width} height={height}>
      <polyline
        points={pts}
        fill="none"
        stroke={improving ? "var(--color-accent)" : "var(--color-text-muted)"}
        strokeWidth={1.5}
      />
    </svg>
  );
}
```

`escalon-web/src/components/wizard/Step1Agent.tsx`:

```tsx
/**
 * TODO(claude-design): Wizard Step 1.
 * Radio picker: "Pick reference" | "Paste code" | "Upload file" | "Describe only"
 * If reference: fetch api.listReferenceAgents(), dropdown of 3 agents. Selecting populates task_description.
 * If paste: mono textarea (min h-[300px]).
 * If upload: file input.
 * Always-shown: task_description textarea (4 lines).
 * "Skip & use defaults" link picks first reference agent + its default_eval_batch.
 * Props: { onNext: (draft: Partial<LoopConfig>) => void }.
 */
export default function Step1Agent({ onNext }: { onNext: () => void }) {
  return (
    <div>
      <h3 className="font-mono text-base mb-4">agent</h3>
      <p className="text-text-secondary text-sm">TODO(claude-design)</p>
      <button onClick={onNext} className="mt-4 px-4 py-2 bg-accent text-[color:var(--color-accent-fg)] rounded">next →</button>
    </div>
  );
}
```

`escalon-web/src/components/wizard/Step2EvalData.tsx`:

```tsx
/**
 * TODO(claude-design): Wizard Step 2.
 * Calls api.matchDatasets(task_description) onMount.
 * If matches.length > 0: show "We found a match: {name} ({n_samples} samples). Use it?" [Yes] [No, upload my own]
 * If no match or user clicks No: 5 input rows {input, ideal_output} with "+ add row" button (max 20).
 * "Skip & auto-generate" link with warning modal.
 * Props: { taskDescription: string; onNext: (draft: Partial<LoopConfig>) => void; onBack: () => void }.
 */
export default function Step2EvalData({
  onNext,
  onBack,
}: {
  onNext: () => void;
  onBack: () => void;
}) {
  return (
    <div>
      <h3 className="font-mono text-base mb-4">eval data</h3>
      <p className="text-text-secondary text-sm">TODO(claude-design)</p>
      <div className="flex gap-2 mt-4">
        <button onClick={onBack} className="px-4 py-2 border border-border rounded">back</button>
        <button onClick={onNext} className="px-4 py-2 bg-accent text-[color:var(--color-accent-fg)] rounded">next →</button>
      </div>
    </div>
  );
}
```

`escalon-web/src/components/wizard/Step3Budget.tsx`:

```tsx
/**
 * TODO(claude-design): Wizard Step 3.
 * Preset radio: quick (5 iter/$1) | standard (20/$5) | deep (100/$25) | continuous (no caps).
 * Custom override toggle → reveals numeric inputs (max_iter, max_cost_usd, max_wall_min).
 * Review card summarizing everything.
 * "Start loop" primary CTA → api.createLoop(cfg) → api.startLoop(loop_id) → navigate(`/loops/${loop_id}`).
 * Props: { draft: Partial<LoopConfig>; onStart: () => Promise<void>; onBack: () => void }.
 */
export default function Step3Budget({
  onStart,
  onBack,
}: {
  onStart: () => Promise<void>;
  onBack: () => void;
}) {
  return (
    <div>
      <h3 className="font-mono text-base mb-4">budget</h3>
      <p className="text-text-secondary text-sm">TODO(claude-design)</p>
      <div className="flex gap-2 mt-4">
        <button onClick={onBack} className="px-4 py-2 border border-border rounded">back</button>
        <button onClick={onStart} className="px-4 py-2 bg-accent text-[color:var(--color-accent-fg)] rounded">start loop</button>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/src/components/
git commit -m "feat(web): component stubs with locked prop interfaces for Claude Design"
```

---

## Task 14: Frontend — Build verification

Ensure the scaffold compiles cleanly before handing off.

**Files:** (none — verification only)

- [ ] **Step 1: Run TypeScript check**

```bash
cd /Users/jollenshoulddai/Desktop/escalon/escalon-web && npm run lint
```

Expected: no type errors. If errors surface (imports, prop types), fix inline — common issues:
- Missing `JSX` global type: add `/// <reference types="react" />` at the top of Header.tsx or use explicit return type `React.ReactElement`
- `@xyflow/react` CSS import requires the CSS loader (Vite handles by default)
- `sse-starlette` event format — frontend parses from `data` only, should be fine

- [ ] **Step 2: Run production build**

```bash
cd /Users/jollenshoulddai/Desktop/escalon/escalon-web && npm run build
```

Expected: `vite build` succeeds, produces `dist/` directory. If build fails:
- Check `vite.config.ts` alias paths
- Check `tsconfig.json` moduleResolution = "bundler"
- Ensure `index.html` references `/src/main.tsx` (not `/main.tsx`)

- [ ] **Step 3: Dev-server smoke test**

```bash
cd /Users/jollenshoulddai/Desktop/escalon/escalon-web && npm run dev &
DEV_PID=$!
sleep 3
curl -sf http://localhost:5173/ > /dev/null && echo "dev server OK"
kill $DEV_PID
```

Expected: "dev server OK". HTML returned with `<div id="root"></div>`.

- [ ] **Step 4: Commit (lockfile only)**

If `package-lock.json` or `pnpm-lock.yaml` was updated by `npm install`, commit the lockfile now:

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/package-lock.json 2>/dev/null || true
git commit -m "chore(web): lockfile after install + build verification" || echo "nothing to commit"
```

---

## Task 15: Design system handoff doc

**Files:**
- Create: `docs/superpowers/specs/design-system.md`

- [ ] **Step 1: Create handoff doc**

Create `docs/superpowers/specs/design-system.md`:

```markdown
# escalon Design System — Claude Design Handoff

**Status:** STARTER (fill in with scraped Modal reference + actual palette)
**Target consumer:** Claude Design + teammate building `escalon-web/`
**Related spec:** `2026-04-24-dashboard-ui-design.md`

---

## Aesthetic reference

Base aesthetic: **Modal Labs** (modal.com).

**Why Modal:**
- Monospace-forward type (reads "autoresearch log")
- Warm near-black (#0e0e0e-ish, not cold #09090b)
- Bright near-lime accent (not Tailwind emerald)
- Pragmatic, not decorative (looks like "developers shipped this")
- Subtle gradients only on hover, not decorative

**Reference screenshots to grab (via Firecrawl):**
```
firecrawl scrape modal.com --format html,screenshot
firecrawl scrape modal.com/blog --format html,screenshot
firecrawl scrape modal.com/docs --format html,screenshot
```

Save to `refs/modal-*.png` and reference in handoff to Claude Design.

---

## Tokens (exposed as CSS vars in `escalon-web/src/design-system/tokens.css`)

See the live `tokens.css` — already seeded with Modal-inspired values. Adjust after scraping exact Modal hex values:

- bg / surface / border / text-primary / text-secondary / text-muted
- accent + accent-fg
- status-accepted / rejected / running / user / codegen / regression

**Typography:**
- `--font-mono: JetBrains Mono, IBM Plex Mono, ui-monospace` (free substitute for Modal's paid Söhne Mono)
- `--font-sans: Inter, ui-sans-serif` (adequate substitute for Söhne)

**Type scale:**
- H1: 32px mono weight 500
- H2: 18px mono weight 500
- Body: 14px sans weight 400
- Label: 11px mono uppercase tracking-wider

---

## Component specs (Claude Design — build these per spec §3, §4, §5, §6)

**Sidebar** (240px fixed):
- Logo + tagline
- "+ New Loop" button (accent bg, black text)
- "Recent" label + 5 rows (status dot + mono name + secondary line)
- Active loop = accent-green left border
- "view all →" link

**Header** (56px):
- Route-specific: loop name+status+controls | loops+filters | wizard step indicator

**LineageTree** (React Flow):
- Top-down orientation
- Nodes: 140×52 rounded box w/ status dot + id + strategy + delta + score
- Accepted spine: thick bright accent-green edges
- Rejected: thin muted edges
- Pan/zoom + fit-to-view

**NodeDetailPanel** (420px slide-in right):
- Strategy/target/layer/source meta
- Delta/score/per-criterion
- Rationale, diff, worst-failing-examples (rejected only), regression banner (if applicable)
- Retry CTA opens directive form pre-filled

**Wizard (3 steps, max-w 640px):**
- Step 1: agent picker (radio + reference dropdown OR paste textarea)
- Step 2: dataset match cards OR 5-row input form
- Step 3: budget preset radio + custom override + review card + "start loop" CTA

**Sparkline** (80×20 SVG polyline):
- Green if improving (last > first), muted if not

---

## Anti-patterns (DO NOT)

Paste this verbatim into Claude Design's context:

- Do NOT use Tailwind default zinc/slate — always use warm neutrals from tokens.css
- Do NOT use Inter for headlines — headlines are MONO (JetBrains Mono)
- Do NOT use emerald-500 or blue-500 — use `var(--color-accent)` only
- Do NOT use default shadcn/ui components unchanged — override with tokens
- Do NOT use glassmorphism, gradient buttons, or motion/animations on load
- Do NOT center everything — left-align content to sidebar, asymmetric where possible
- Do NOT use stock lucide icons for primary surfaces — icons are secondary
- Do NOT pad everything with p-6 — whitespace is opinionated per surface
- Do NOT use dashboard-metric-cards (big number + trend arrow bloat)

**Do:**
- Use the existing tokens via `var(--color-*)` or Tailwind extended classes (`bg-bg`, `text-text-primary`, `bg-accent`)
- Use the existing `.status-dot.<state>` classes from `global.css`
- Use mono font for all data + code + ids; sans for prose
- Small-caps uppercase labels (`text-[11px] uppercase tracking-wider text-text-secondary`)
- Bordered but not shadowed cards (`border border-border bg-surface`)
- Generous top whitespace before h2/h3

---

## File structure Claude Design fills

```
escalon-web/src/
├── routes/
│   ├── LoopList.tsx          # TODO marker inside
│   ├── LoopViewer.tsx        # TODO marker
│   └── NewLoop.tsx           # TODO marker
└── components/
    ├── Sidebar.tsx           # partial (has data wiring), TODO for final layout
    ├── Header.tsx            # stub
    ├── LineageTree.tsx       # stub (React Flow integration)
    ├── NodeDetailPanel.tsx   # stub
    ├── EventLog.tsx          # stub
    ├── CurrentBestCard.tsx   # stub
    ├── DirectiveForm.tsx     # stub
    ├── Sparkline.tsx         # stub
    └── wizard/
        ├── Step1Agent.tsx    # stub
        ├── Step2EvalData.tsx # stub
        └── Step3Budget.tsx   # stub
```

Each file has a `TODO(claude-design)` JSDoc at the top describing exactly what to render. Prop interfaces are LOCKED — Claude Design should not change them. Data fetching / state wiring is pre-implemented; Claude Design is filling in JSX + Tailwind classes.

---

## Handoff checklist for teammate

1. Scrape Modal for exact palette/type (Firecrawl + refs/)
2. Update `escalon-web/src/design-system/tokens.css` with scraped hex values
3. Run `cd escalon-web && npm run dev` — backend at :8000, frontend at :5173
4. Open `http://localhost:5173/` — placeholder UI loads
5. Feed Claude Design: this doc + one ref screenshot + one file at a time
6. Iterate on each component with visual verification in browser
```

- [ ] **Step 2: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add docs/superpowers/specs/design-system.md
git commit -m "docs: design system handoff for Claude Design teammate"
```

---

## Task 16: README for escalon-web

**Files:**
- Create: `escalon-web/README.md`

- [ ] **Step 1: Create README**

Create `escalon-web/README.md`:

```markdown
# escalon-web

Frontend dashboard for escalon autoresearch platform. Vite + React + TypeScript + Tailwind v4.

## Setup

```bash
cd escalon-web
npm install
```

## Development

Run backend first (from repo root):
```bash
cd .. && uv run uvicorn escalon.api.main:app --reload --port 8000
```

Then run frontend:
```bash
npm run dev
```

- Backend: http://localhost:8000
- Frontend: http://localhost:5173 (proxies /api → backend)

## Routes

- `/` — loop list
- `/new` — 3-step wizard
- `/loops/:loop_id` — live loop viewer

## Key files

- `src/lib/types.ts` — TypeScript types mirroring backend pydantic models
- `src/lib/api.ts` — REST client
- `src/lib/sse.ts` — SSE subscription helper
- `src/store/useLoopStore.ts` — zustand global state
- `src/design-system/tokens.css` — color/type/spacing CSS vars

## Build

```bash
npm run build    # outputs dist/
npm run preview  # serves dist/ locally
```

## For Claude Design

See `../docs/superpowers/specs/design-system.md` for aesthetic anchors + anti-patterns. Each component in `src/components/` has a `TODO(claude-design)` comment with the exact visual spec.

Prop interfaces are locked — do not change them without updating `src/lib/types.ts` and corresponding callers.
```

- [ ] **Step 2: Commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git add escalon-web/README.md
git commit -m "docs(web): README with setup + Claude Design pointer"
```

---

## Task 17: End-to-end integration smoke

Verify backend + frontend wiring: create a loop via API, start it, poll tree, confirm frontend receives data.

**Files:**
- Create: `tests/loop/test_dashboard_integration.py`

- [ ] **Step 1: Write integration test**

Create `tests/loop/test_dashboard_integration.py`:

```python
"""End-to-end smoke: backend endpoints for dashboard wiring. Spec §13 MUST-SHIP."""

from __future__ import annotations

import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from escalon.api.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALON_DB_PATH", str(tmp_path / "escalon.db"))
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_reference_agents_list(client):
    resp = client.get("/api/reference-agents")
    assert resp.status_code == 200
    assert len(resp.json()["agents"]) == 3


def test_datasets_match_humaneval(client):
    resp = client.get("/api/datasets/match", params={"task": "humaneval coding"})
    matches = resp.json()["matches"]
    assert any(m["dataset_id"] == "humaneval" for m in matches)


def test_create_list_start_tree_flow(client):
    cfg = {
        "agent": {
            "id": "v0-init",
            "spec": {
                "agent_id": "humor",
                "archetype": "solo",
                "task_description": "funny captions",
                "blocks": [
                    {"id": "b0", "name": "captioner", "prompt": "be funny",
                     "model": "haiku", "max_tokens": 1024, "temperature": 0.0, "meta": {}},
                ],
                "tools": [],
                "meta": {},
            },
            "score": 0.0, "layer": 0, "arch_profile": None,
        },
        "eval_batch": [{"input": f"cartoon-{i}"} for i in range(3)],
        "rubric": {"criteria": [{"name": "funny", "description": "is it funny", "weight": 1.0}]},
        "strategy_library": ["prompt-rewrite"],
        "mode": "one_shot",
        "budget": {"max_iterations": 2, "max_cost_usd": None, "max_wall_seconds": None, "plateau_patience": None},
    }

    # Create
    resp = client.post("/api/loops", json=cfg)
    assert resp.status_code == 200
    loop_id = resp.json()["loop_id"]

    # Start (mock pipeline)
    resp = client.post(f"/api/loops/{loop_id}/start")
    assert resp.status_code in (200, 202)
    assert resp.json()["started"] is True

    # Give the background task time to complete
    for _ in range(30):
        time.sleep(0.2)
        tree_resp = client.get(f"/api/loops/{loop_id}/tree")
        if tree_resp.status_code == 200 and len(tree_resp.json().get("nodes", [])) >= 1:
            break

    # Tree populated
    assert tree_resp.status_code == 200
    nodes = tree_resp.json()["nodes"]
    assert len(nodes) >= 1
    assert nodes[0]["id"] is not None

    # List shows our loop
    list_resp = client.get("/api/loops")
    assert list_resp.status_code == 200
    ids = [l["id"] for l in list_resp.json()["loops"]]
    assert loop_id in ids

    # Node detail for root
    root_id = nodes[0]["id"]
    node_resp = client.get(f"/api/loops/{loop_id}/nodes/{root_id}")
    assert node_resp.status_code == 200
    assert node_resp.json()["id"] == root_id
```

- [ ] **Step 2: Run the test**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/loop/test_dashboard_integration.py -v
```

Expected: all 3 tests pass. The third is the critical one — verifies the full create → start → tree flow.

**If the start endpoint test fails** because the async task isn't completing in time: increase the retry loop from 30 iterations (6s) to 60 (12s). The mock pipeline runs 3 baseline evals + 2 iterations + spot-checks = ~5-6 seconds of real async work.

- [ ] **Step 3: Run full backend suite (regression check)**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/ -q 2>&1 | tail -5
```

Expected: all green.

- [ ] **Step 4: Ruff + commit**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check tests/loop/test_dashboard_integration.py
git add tests/loop/test_dashboard_integration.py
git commit -m "test(api): end-to-end dashboard integration smoke"
```

---

## Task 18: Final sweep

- [ ] **Step 1: Run everything**

```bash
cd /Users/jollenshoulddai/Desktop/escalon && uv run pytest tests/ -q 2>&1 | tail -5
cd /Users/jollenshoulddai/Desktop/escalon && uv run ruff check src/ tests/
cd /Users/jollenshoulddai/Desktop/escalon/escalon-web && npm run lint
cd /Users/jollenshoulddai/Desktop/escalon/escalon-web && npm run build
```

All must pass / be clean.

- [ ] **Step 2: Commit (if any trivial lint fixes needed)**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
# Only if fixes landed
git add -A && git commit -m "chore: final lint sweep" || echo "nothing to commit"
```

- [ ] **Step 3: Summary to user**

Report: task count shipped, total backend + frontend lines, all tests passing, handoff docs ready for teammate.

---

## Acceptance checklist (verify before declaring done)

- [ ] 5 new backend endpoints land: `GET /api/reference-agents`, `GET /api/datasets/match`, `GET /api/loops`, `GET /api/loops/{id}/nodes/{node_id}`, `POST /api/loops/{id}/start`
- [ ] Background mock pipeline runs on POST /start and populates lineage table
- [ ] All backend tests green
- [ ] `escalon-web/` compiles (`npm run build` succeeds)
- [ ] `escalon-web/` type-checks clean (`npm run lint`)
- [ ] Frontend dev server runs, `/` renders without console errors
- [ ] All TypeScript types mirror backend pydantic (LineageNode, LoopConfig, LoopEvent, LoopListEntry)
- [ ] API client has every endpoint wrapped with typed signatures
- [ ] SSE manager auto-reconnects with lastSeq
- [ ] zustand store persists wizard draft + event cursors to localStorage
- [ ] Router has 3 routes
- [ ] 11 component stubs with locked prop interfaces + `TODO(claude-design)` comments
- [ ] `design-system.md` handoff doc written
- [ ] `escalon-web/README.md` written

---

## What this plan does NOT deliver

Per spec §11, the following are deferred to separate plans:

1. **Claude Design output** — the actual JSX / Tailwind classes / visual polish. That's the teammate's work with Claude Design.
2. **Modal scrape + exact palette** — teammate does this in their first session with Firecrawl + updates `tokens.css`.
3. **Pause/resume/halt endpoints functional** — v1 (backend has stubs; buttons styled but disabled)
4. **Directive endpoint wired end-to-end** — v1 (form renders; submit returns 501)
5. **Compare runs** — v1
6. **PNG export of tree** — v1
7. **Mobile responsiveness** — not targeted
8. **Auth / multi-user** — Layer 7
9. **Layer 5 chat wizard** — replaces Step 1 content later; routes stay the same
10. **Real LLM pipeline integration** — Layer 7 hardening swaps mock pipeline for real eval/diagnose/pick via integrations.py
