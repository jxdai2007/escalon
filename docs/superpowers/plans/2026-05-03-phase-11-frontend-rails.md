# Phase 11 — Frontend Rails (T1.1 Demo Polish) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Light up the LoopViewer rails so a T1.1 demo shows everything the backend already emits — research notes (D1 reflections + D2 discovery findings when P9 ships), rubric version history with diff, plateau modal with approve/reject/edit on radical proposals, dynamic block-list (no more hardcoded `["planner","coder","tester","captioner","react_agent"]`), and a calibration anchor inspector on every scored cell.

**Architecture:** Frontend-only changes plus three small backend support endpoints (`GET /api/loops/{id}/blocks`, `GET /api/loops/{id}/rubric/versions`, `POST /api/loops/{id}/rubric/edit`). Existing event kinds (`reflection_emitted`, `rubric_evolved`, `rubric_evolution_pending`) already fire from earlier phases — this plan reads and renders them. The four new event kinds for D2 discovery (`discovery_started`, `discovery_finding`, `discovery_completed`, `strategy_proposed`) are declared in `EventKind` here so the rail handles them gracefully whether or not P9 has shipped; if P9 is unshipped the rail simply shows zero discovery rows.

**Tech Stack:** React 18, Zustand, TypeScript, FastAPI, SQLite, Vitest, Pytest.

**Spec reference:** `docs/superpowers/specs/2026-04-25-escalon-v2-redesign.md` §4.10 (Reflection + Discovery output schemas), §4.11 (Frontend file list — modified `LoopViewer.tsx` rails), §4.12 (API surface additions: blocks, rubric/versions, rubric/edit), §10 (DoD T1.1 — viewer must show "research notes rail, rubric version history, council histogram per cell, calibration anchors used per scoring decision"), §5 Example A step 7 (data-flow walkthrough of the rails during a live run).

**Master plan reference:** `docs/superpowers/plans/2026-04-25-escalon-v2-t1-1.md` "Where this plan ends, and what comes next" table — row "Frontend rails (T1.1 demo polish)".

---

## Scope

**IN scope:**
- Backend: three small read endpoints + one write endpoint for rubric edits.
- Frontend types + API client wiring for those endpoints + new event kinds.
- `LoopViewer.tsx` modifications:
  - dynamic block list (replace `DEFAULT_TARGETS` with `/blocks` fetch).
  - new rail section: **research notes** (D1 reflection rows; placeholder for D2 once P9 ships).
  - new rail section: **rubric** (current criteria + drift bars + version history with diff).
  - **plateau modal** triggered by `rubric_evolution_pending` event — three buttons: approve, reject, edit (edit opens an inline editor that PUTs the modified rubric).
  - **calibration anchor inspector** on each scored node — modal/popover that shows the calibration items the judge consumed for that score, sourced from `loop.calibration_set` + `node.eval_metadata.anchors_used` (already persisted by Phase 3 council).

**OUT of scope:**
- D2 discovery itself (Phase 9 — separate plan). This plan defines the event kinds + rail layout so they render when P9 lights them up.
- Dynamic targets in advanced wizard fields (those live in Phase 10 wizard plan).
- New SSE channels — we reuse `/api/loops/:id/events`.
- Mobile responsiveness beyond what existing CSS already handles.

---

## File Structure

### New backend files

| Path | Lines (approx) | Responsibility |
|---|---|---|
| `tests/api/test_blocks_endpoint.py` | 90 | TDD for `GET /api/loops/{id}/blocks` |
| `tests/api/test_rubric_versions_endpoint.py` | 120 | TDD for `GET /api/loops/{id}/rubric/versions` |
| `tests/api/test_rubric_edit_endpoint.py` | 110 | TDD for `POST /api/loops/{id}/rubric/edit` |

### Modified backend files

| Path | Why |
|---|---|
| `src/escalon/api/loops.py` | Add three endpoints under existing router |
| `src/escalon/loop/storage.py` | Add `update_loop_rubric()` helper (used by edit endpoint) |
| `src/escalon/loop/events.py` | Add four event kinds: `discovery_started`, `discovery_finding`, `discovery_completed`, `strategy_proposed` (declared now, emitted in P9) |

### New frontend files

| Path | Lines (approx) | Responsibility |
|---|---|---|
| `escalon-web/src/components/viewer/ResearchNotesRail.tsx` | 180 | Render reflection + discovery rows from event stream |
| `escalon-web/src/components/viewer/RubricRail.tsx` | 220 | Current rubric chips + drift bars + version-diff dropdown |
| `escalon-web/src/components/viewer/PlateauModal.tsx` | 240 | Approve/reject/edit modal triggered by `rubric_evolution_pending` |
| `escalon-web/src/components/viewer/CalibrationAnchorPopover.tsx` | 140 | Popover triggered from a scored node showing anchors used |
| `escalon-web/src/components/viewer/RubricDiff.tsx` | 90 | Pure side-by-side criterion diff (used by RubricRail history + PlateauModal) |
| `escalon-web/src/lib/loop-blocks.ts` | 50 | `useLoopBlocks(loopId)` hook (cached fetch) |
| `escalon-web/src/lib/rubric-versions.ts` | 60 | `useRubricVersions(loopId)` hook + invalidation on `rubric_evolved` event |

### Modified frontend files

| Path | Why |
|---|---|
| `escalon-web/src/lib/types.ts` | Extend `EventKind`, add `LoopBlock`, `RubricVersion`, `RubricCriterion`, `ReflectionNotePayload`, `DiscoveryFindingPayload`, `StrategyProposalPayload` |
| `escalon-web/src/lib/api.ts` | Add `getBlocks`, `getRubricVersions`, `editRubric`, `approveRubric`, `rejectRubric` |
| `escalon-web/src/routes/LoopViewer.tsx` | Mount the new rails, replace `DEFAULT_TARGETS`, mount PlateauModal, wire CalibrationAnchorPopover into NodeDetailPanel |
| `escalon-web/src/components/NodeDetailPanel.tsx` | Add anchor inspector trigger button |

### Untouched

`Start.tsx`, wizard step components, `Strategies.tsx`, `Agents.tsx`, `Rubrics.tsx`, `RunSim.tsx`, `Bakeoff*.tsx`, all backend pipeline / engine / eval modules. Phase 11 is presentation, not pipeline.

---

## Build Order

Phase 0 → backend endpoints (TDD) → frontend types + api → dynamic blocks → research notes rail → rubric rail → plateau modal → calibration popover → final smoke.

---

## Phase 0 — Worktree + branch setup

### Task 0: Reset partial work

**Files:** none (git ops)

- [ ] **Step 1: Verify clean working tree on `master`**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
git status --short
```

Expected: clean (or only the unrelated " 2"/" 3" duplicate files documented in the conversation start). If anything in `src/escalon/api/loops.py`, `escalon-web/src/routes/LoopViewer.tsx`, or `escalon-web/src/lib/types.ts` is modified, stash it: `git stash push -m "pre-p11"`.

- [ ] **Step 2: Create branch**

```bash
git checkout -b escalon-v2-p11-frontend-rails
```

- [ ] **Step 3: Verify backend + frontend run locally**

```bash
cd /Users/jollenshoulddai/Desktop/escalon
uv run pytest tests/loop -q 2>&1 | tail -20
cd escalon-web && npm run lint && npm run build 2>&1 | tail -20
```

Expected: pytest collects and passes existing loop tests; vite build succeeds. If anything is broken on master, fix-then-rebase before continuing — P11 is purely additive and shouldn't be debugging unrelated breakage.

- [ ] **Step 4: Commit branch marker**

No code change yet; nothing to commit. Move on.

---

## Phase 1 — Backend support endpoints

Three endpoints. Each is TDD: write the test, watch it fail, write the route, watch it pass, commit.

### Task 1: `GET /api/loops/{id}/blocks` — dynamic block list

**Files:**
- Test: `tests/api/test_blocks_endpoint.py` (create)
- Modify: `src/escalon/api/loops.py` (add route after the existing `@router.get("")` list-loops route, around line 264 — but always insert BEFORE the `/{loop_id}/nodes/{node_id}` route to avoid path ambiguity; placing it right after the `/result` route is clean)

**Why this exists:** `LoopViewer.tsx:276` hardcodes `DEFAULT_TARGETS = ["planner", "coder", "tester", "captioner", "react_agent"]`. Custom-described agents (Phase 1 of the master plan) have arbitrary block ids from `agent_spec_json.blocks[].id`. The viewer needs an authoritative list.

- [ ] **Step 1: Write failing test**

```python
# tests/api/test_blocks_endpoint.py
"""GET /api/loops/{id}/blocks returns the block ids declared in the loop's
AgentSpec. Spec §4.11 (LoopViewer dynamic block list) and §4.12."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from escalon.api.app import app
from escalon.loop.storage import insert_loop_meta, _conn_for_tests


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "blocks.sqlite"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    return TestClient(app)


def _seed_loop(loop_id: str, blocks: list[dict]) -> None:
    spec = {"name": "t", "blocks": blocks, "version_id": "v0"}
    insert_loop_meta(loop_id=loop_id, agent_spec_json=json.dumps(spec))


def test_blocks_returns_ids_from_agent_spec(client):
    _seed_loop("loop-1", blocks=[
        {"id": "stylist", "prompt": "..."},
        {"id": "punchline", "prompt": "..."},
    ])
    res = client.get("/api/loops/loop-1/blocks")
    assert res.status_code == 200
    body = res.json()
    assert body["loop_id"] == "loop-1"
    assert body["blocks"] == [
        {"id": "stylist"},
        {"id": "punchline"},
    ]


def test_blocks_404_when_loop_missing(client):
    res = client.get("/api/loops/nonexistent/blocks")
    assert res.status_code == 404


def test_blocks_empty_list_when_spec_has_no_blocks(client):
    _seed_loop("loop-2", blocks=[])
    res = client.get("/api/loops/loop-2/blocks")
    assert res.status_code == 200
    assert res.json() == {"loop_id": "loop-2", "blocks": []}
```

> **Note on `_conn_for_tests`:** if `storage.py` does not expose a test helper, use whatever the existing api tests use (`tests/api/test_loops_endpoint.py` is the reference). Match its fixture style exactly.

- [ ] **Step 2: Run test — confirm fail**

```bash
uv run pytest tests/api/test_blocks_endpoint.py -v
```

Expected: 3 failures, all `404 NOT FOUND` or `AttributeError` (route not defined).

- [ ] **Step 3: Add the route**

Insert into `src/escalon/api/loops.py` immediately after the `@router.get("/{loop_id}/result")` block (around line 233):

```python
@router.get("/{loop_id}/blocks")
async def get_loop_blocks(loop_id: str) -> dict:
    """Return the list of block ids declared in the loop's AgentSpec.

    Used by the viewer to render dynamic target chips (replacing the legacy
    hardcoded planner/coder/tester list). Spec §4.11.
    """
    import json as _json

    conn = _conn()
    try:
        row = conn.execute(
            "SELECT agent_spec_json FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        spec = _json.loads(row["agent_spec_json"] or "{}")
        blocks = spec.get("blocks") or []
        return {
            "loop_id": loop_id,
            "blocks": [{"id": b["id"]} for b in blocks if b.get("id")],
        }
    finally:
        conn.close()
```

- [ ] **Step 4: Run test — confirm pass**

```bash
uv run pytest tests/api/test_blocks_endpoint.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/api/loops.py tests/api/test_blocks_endpoint.py
git commit -m "feat(api): GET /api/loops/{id}/blocks — dynamic block list from agent_spec"
```

---

### Task 2: `GET /api/loops/{id}/rubric/versions` — version history

**Files:**
- Test: `tests/api/test_rubric_versions_endpoint.py` (create)
- Modify: `src/escalon/api/loops.py` (add after the `/blocks` route)

**Why this exists:** Rubric rail must show the full evolution history (gentle Phase 4, radical Phase 8). `loop/storage.py:246` already exposes `load_rubric_versions(conn, loop_id=...)` returning all rows ordered by `created_at`.

- [ ] **Step 1: Write failing test**

```python
# tests/api/test_rubric_versions_endpoint.py
"""GET /api/loops/{id}/rubric/versions returns the immutable rubric history.
Spec §4.11 (Rubric rail) and §4.12."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from escalon.api.app import app
from escalon.loop.storage import insert_loop_meta, insert_rubric_version, _conn


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "rubrics.sqlite"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    return TestClient(app)


def _criteria(*items):
    return json.dumps([
        {"name": n, "description": d, "weight": w} for (n, d, w) in items
    ])


def test_versions_ordered_by_creation(client):
    insert_loop_meta(loop_id="loop-1", agent_spec_json="{}")
    conn = _conn()
    try:
        insert_rubric_version(
            conn, version_id="v0", loop_id="loop-1",
            parent_version_id=None, layer_introduced=0,
            criteria_json=_criteria(("clarity", "is it clear", 1.0)),
            generated_from="initial", council_drift_summary_json=None,
        )
        insert_rubric_version(
            conn, version_id="v1", loop_id="loop-1",
            parent_version_id="v0", layer_introduced=2,
            criteria_json=_criteria(
                ("clarity", "tight, no fluff", 0.6),
                ("surprise", "ending should subvert", 0.4),
            ),
            generated_from="evolve_gentle",
            council_drift_summary_json=json.dumps({"surprise": 0.7}),
        )
    finally:
        conn.close()

    res = client.get("/api/loops/loop-1/rubric/versions")
    assert res.status_code == 200
    body = res.json()
    assert body["loop_id"] == "loop-1"
    versions = body["versions"]
    assert [v["id"] for v in versions] == ["v0", "v1"]
    assert versions[0]["criteria"] == [
        {"name": "clarity", "description": "is it clear", "weight": 1.0},
    ]
    assert versions[1]["parent_version_id"] == "v0"
    assert versions[1]["generated_from"] == "evolve_gentle"
    assert versions[1]["council_drift_summary"] == {"surprise": 0.7}
    assert versions[1]["layer_introduced"] == 2


def test_versions_404_when_loop_missing(client):
    res = client.get("/api/loops/none/rubric/versions")
    assert res.status_code == 404


def test_versions_empty_when_no_evolutions(client):
    insert_loop_meta(loop_id="loop-2", agent_spec_json="{}")
    res = client.get("/api/loops/loop-2/rubric/versions")
    assert res.status_code == 200
    assert res.json() == {"loop_id": "loop-2", "versions": []}
```

- [ ] **Step 2: Run test — confirm fail**

```bash
uv run pytest tests/api/test_rubric_versions_endpoint.py -v
```

Expected: 3 failures, route undefined.

- [ ] **Step 3: Add the route**

Insert into `src/escalon/api/loops.py` immediately after the `/blocks` route:

```python
@router.get("/{loop_id}/rubric/versions")
async def get_rubric_versions(loop_id: str) -> dict:
    """Return all rubric versions for a loop, oldest first.

    Each version is immutable; mutations create new rows. The viewer's rubric
    rail uses this to render the version dropdown + diff between adjacent
    versions. Spec §4.11.
    """
    import json as _json

    from ..loop.storage import load_rubric_versions

    conn = _conn()
    try:
        row = conn.execute(
            "SELECT id FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        rows = load_rubric_versions(conn, loop_id=loop_id)
    finally:
        conn.close()

    versions = []
    for r in rows:
        criteria = _json.loads(r.get("criteria_json") or "[]")
        drift_raw = r.get("council_drift_summary_json")
        drift = _json.loads(drift_raw) if drift_raw else None
        versions.append({
            "id": r["id"],
            "parent_version_id": r.get("parent_version_id"),
            "layer_introduced": r["layer_introduced"],
            "criteria": criteria,
            "generated_from": r["generated_from"],
            "council_drift_summary": drift,
            "created_at": r.get("created_at"),
        })
    return {"loop_id": loop_id, "versions": versions}
```

- [ ] **Step 4: Run test — confirm pass**

```bash
uv run pytest tests/api/test_rubric_versions_endpoint.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/api/loops.py tests/api/test_rubric_versions_endpoint.py
git commit -m "feat(api): GET /api/loops/{id}/rubric/versions — immutable history"
```

---

### Task 3: `POST /api/loops/{id}/rubric/edit` — user-edited rubric during plateau

**Files:**
- Test: `tests/api/test_rubric_edit_endpoint.py` (create)
- Modify: `src/escalon/loop/storage.py` (add `update_loop_rubric` helper) and `src/escalon/api/loops.py` (add route)

**Why this exists:** spec §4.10 plateau gate offers three buttons (approve / reject / edit). Approve and reject already exist (loops.py:487 and 557). Edit takes the user-edited rubric, persists it as a new `rubric_version` (parent = current), submits a `rubric_decision` directive with `approved=True, rubric=user_edited`, and resumes the engine. The engine's existing `_apply_pending_rubric_decision` handles the rest.

- [ ] **Step 1: Add storage helper**

Edit `src/escalon/loop/storage.py` — after the existing `insert_rubric_version` function (around line 248), add:

```python
def get_current_rubric_version_id(
    conn: sqlite3.Connection, *, loop_id: str,
) -> str | None:
    """Return the most recent rubric version id for a loop, or None."""
    row = conn.execute(
        "SELECT id FROM rubric_versions WHERE loop_id=? "
        "ORDER BY created_at DESC LIMIT 1",
        (loop_id,),
    ).fetchone()
    return row["id"] if row else None
```

- [ ] **Step 2: Write failing test**

```python
# tests/api/test_rubric_edit_endpoint.py
"""POST /api/loops/{id}/rubric/edit — user-edited rubric path during plateau.
Persists a new rubric_version, writes a rubric_decision directive, resumes.
Spec §4.10 (plateau modal: approve/reject/edit) and §4.12."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from escalon.api.app import app
from escalon.loop.storage import (
    _conn, insert_loop_meta, insert_rubric_version, set_pending_directive,
    set_loop_paused, load_rubric_versions, pop_pending_directive,
)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "edit.sqlite"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    return TestClient(app)


def _seed_with_pending_proposal(loop_id: str) -> None:
    insert_loop_meta(loop_id=loop_id, agent_spec_json="{}")
    conn = _conn()
    try:
        insert_rubric_version(
            conn, version_id="v0", loop_id=loop_id,
            parent_version_id=None, layer_introduced=0,
            criteria_json=json.dumps([
                {"name": "clarity", "description": "x", "weight": 1.0},
            ]),
            generated_from="initial", council_drift_summary_json=None,
        )
        proposal = {
            "proposed_rubric": {"criteria": [
                {"name": "clarity", "description": "tight, no fluff", "weight": 0.5},
                {"name": "novelty", "description": "fresh framing", "weight": 0.5},
            ]},
        }
        set_pending_directive(
            conn, loop_id=loop_id, kind="rubric_proposal",
            payload_json=json.dumps(proposal),
            expires_at="2099-01-01T00:00:00+00:00",
        )
        set_loop_paused(conn, loop_id=loop_id, paused=True)
    finally:
        conn.close()


def test_edit_persists_new_version_and_directive(client):
    _seed_with_pending_proposal("loop-1")
    edited = {
        "criteria": [
            {"name": "clarity", "description": "tight, terse", "weight": 0.4},
            {"name": "novelty", "description": "subverts expectation", "weight": 0.6},
        ],
    }
    res = client.post(
        "/api/loops/loop-1/rubric/edit",
        json={"rubric": edited, "rationale": "I want surprise to weight more"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["new_version_id"]
    new_id = body["new_version_id"]

    conn = _conn()
    try:
        versions = load_rubric_versions(conn, loop_id="loop-1")
        ids = [v["id"] for v in versions]
        assert new_id in ids
        new_row = next(v for v in versions if v["id"] == new_id)
        assert new_row["parent_version_id"] == "v0"
        assert new_row["generated_from"] == "user_edit"
        assert json.loads(new_row["criteria_json"]) == edited["criteria"]

        popped = pop_pending_directive(conn, loop_id="loop-1")
        assert popped is not None
        assert popped["kind"] == "rubric_decision"
        decision = json.loads(popped["payload_json"])
        assert decision["approved"] is True
        assert decision["rubric"] == edited
    finally:
        conn.close()


def test_edit_rejects_missing_criteria(client):
    _seed_with_pending_proposal("loop-2")
    res = client.post(
        "/api/loops/loop-2/rubric/edit",
        json={"rubric": {"criteria": []}},
    )
    assert res.status_code == 400


def test_edit_404_when_loop_missing(client):
    res = client.post(
        "/api/loops/none/rubric/edit",
        json={"rubric": {"criteria": [
            {"name": "x", "description": "y", "weight": 1.0},
        ]}},
    )
    assert res.status_code == 404
```

- [ ] **Step 3: Run test — confirm fail**

```bash
uv run pytest tests/api/test_rubric_edit_endpoint.py -v
```

Expected: 3 failures.

- [ ] **Step 4: Add the route**

Insert into `src/escalon/api/loops.py` directly after the `/rubric/reject` route (around line 600):

```python
class RubricEditBody(BaseModel):
    """Body for POST /rubric/edit. The user-edited rubric replaces the
    engine-proposed one; the edit is persisted as a new rubric_version
    (parent=current) and a rubric_decision directive resumes the engine.
    """
    rubric: dict
    rationale: str | None = None


@router.post("/{loop_id}/rubric/edit")
async def edit_radical_rubric(loop_id: str, body: RubricEditBody) -> dict:
    """Approve a radical proposal with user edits.

    Differs from /rubric/approve by persisting a NEW rubric_version with
    `generated_from='user_edit'` before submitting the directive. Spec §4.10.
    """
    import json as _json
    from datetime import UTC, datetime as _dt, timedelta as _td
    from uuid import uuid4

    from ..loop.pause_registry import resume as _resume
    from ..loop.storage import (
        get_current_rubric_version_id, insert_rubric_version,
        set_loop_paused, set_pending_directive,
    )

    rubric = body.rubric
    if not isinstance(rubric, dict) or not rubric.get("criteria"):
        raise HTTPException(status_code=400, detail="rubric.criteria required")
    criteria = rubric["criteria"]
    if not isinstance(criteria, list) or len(criteria) == 0:
        raise HTTPException(status_code=400, detail="rubric.criteria must be non-empty list")

    conn = _conn()
    try:
        loop_row = conn.execute(
            "SELECT id FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if loop_row is None:
            raise HTTPException(status_code=404, detail="loop not found")

        parent_id = get_current_rubric_version_id(conn, loop_id=loop_id)
        new_id = str(uuid4())
        # layer_introduced unknown at edit time — use -1 sentinel; engine writes
        # a real layer when it applies the decision. Mirror existing convention
        # where the radical-proposed version stamps the actual layer on apply.
        insert_rubric_version(
            conn, version_id=new_id, loop_id=loop_id,
            parent_version_id=parent_id, layer_introduced=-1,
            criteria_json=_json.dumps(criteria),
            generated_from="user_edit",
            council_drift_summary_json=None,
        )

        decision_payload = {
            "approved": True,
            "rubric": rubric,
            "rationale": body.rationale or "",
            "edited_version_id": new_id,
        }
        expires = (_dt.now(UTC) + _td(hours=24)).isoformat()
        set_pending_directive(
            conn, loop_id=loop_id, kind="rubric_decision",
            payload_json=_json.dumps(decision_payload), expires_at=expires,
        )
        _resume(loop_id)
        set_loop_paused(conn, loop_id=loop_id, paused=False)

        next_seq = (
            conn.execute(
                "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?",
                (loop_id,),
            ).fetchone()[0]
        )
        insert_event(
            conn,
            Event(loop_id=loop_id, sequence_id=next_seq, kind="loop_resumed",
                  data={"by": "user", "reason": "rubric_edited",
                        "edited_version_id": new_id}),
        )
    finally:
        conn.close()
    return {"ok": True, "approved": True, "new_version_id": new_id}
```

- [ ] **Step 5: Run test — confirm pass**

```bash
uv run pytest tests/api/test_rubric_edit_endpoint.py -v
```

Expected: 3 passed.

- [ ] **Step 6: Commit**

```bash
git add src/escalon/api/loops.py src/escalon/loop/storage.py tests/api/test_rubric_edit_endpoint.py
git commit -m "feat(api): POST /api/loops/{id}/rubric/edit — user-edited radical rubric"
```

---

### Task 4: Declare four discovery event kinds in events.py

**Files:**
- Modify: `src/escalon/loop/events.py:10-32`
- Test: `tests/loop/test_events_kinds.py` (create — minimal)

**Why this exists:** The frontend rail will pattern-match on these kinds. Declaring them in `EVENT_KINDS` now means P9 can emit them later without a schema migration; meanwhile the rail handles them as zero-row no-ops.

- [ ] **Step 1: Write failing test**

```python
# tests/loop/test_events_kinds.py
"""EVENT_KINDS roster — declares the four D2 discovery event kinds reserved
for Phase 9. Spec §4.10 (D2 schema) + Phase 11 frontend declares them."""

from escalon.loop.events import EVENT_KINDS


def test_discovery_kinds_declared():
    expected = {
        "discovery_started",
        "discovery_finding",
        "discovery_completed",
        "strategy_proposed",
    }
    assert expected.issubset(EVENT_KINDS), (
        f"missing: {sorted(expected - EVENT_KINDS)}"
    )
```

- [ ] **Step 2: Run test — confirm fail**

```bash
uv run pytest tests/loop/test_events_kinds.py -v
```

Expected: AssertionError listing all four missing kinds.

- [ ] **Step 3: Add to `EVENT_KINDS`**

Edit `src/escalon/loop/events.py` lines 10-32 — replace the frozenset with:

```python
EVENT_KINDS: frozenset[str] = frozenset({
    "baseline_scored",
    "iteration_start",
    "diagnosis_done",
    "strategy_picked",
    "variant_built",
    "variant_build_failed",
    "variant_scored",
    "variant_accepted",
    "variant_rejected",
    "layer_advanced",
    "user_directive",
    "failure_logged",
    "evaluator_degraded",
    "regression_detected",
    "loop_paused",
    "loop_resumed",
    "rubric_evolved",
    "rubric_evolution_failed",
    "rubric_evolution_pending",
    "rubric_evolution_rejected",
    "reflection_emitted",
    # Phase 9 / D2 — declared here for the frontend rail; emitted by P9.
    "discovery_started",
    "discovery_finding",
    "discovery_completed",
    "strategy_proposed",
})
```

- [ ] **Step 4: Run test — confirm pass**

```bash
uv run pytest tests/loop/test_events_kinds.py -v
```

Expected: 1 passed.

- [ ] **Step 5: Commit**

```bash
git add src/escalon/loop/events.py tests/loop/test_events_kinds.py
git commit -m "feat(events): reserve four D2 discovery event kinds for P9"
```

---

## Phase 2 — Frontend types + API client

### Task 5: Extend `types.ts`

**Files:** `escalon-web/src/lib/types.ts`

- [ ] **Step 1: Add new types**

Edit `escalon-web/src/lib/types.ts`. Find the `EventKind` union (lines 74-90) and replace with:

```typescript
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
  | "loop_paused"
  | "loop_resumed"
  | "rubric_evolved"
  | "rubric_evolution_failed"
  | "rubric_evolution_pending"
  | "rubric_evolution_rejected"
  | "reflection_emitted"
  | "discovery_started"
  | "discovery_finding"
  | "discovery_completed"
  | "strategy_proposed";
```

Then append at the bottom of the file (after the existing exports):

```typescript
// ── Phase 11 viewer rail types ────────────────────────────────────

export interface LoopBlock {
  id: string;
}

export interface RubricCriterion {
  name: string;
  description: string;
  weight: number;
}

export interface RubricVersion {
  id: string;
  parent_version_id: string | null;
  layer_introduced: number;
  criteria: RubricCriterion[];
  generated_from: string; // "initial" | "evolve_gentle" | "evolve_radical" | "user_edit"
  council_drift_summary: Record<string, number> | null;
  created_at: string | null;
}

// Payload of a `reflection_emitted` event (synthesize_reflection.to_dict()).
export interface ReflectionNotePayload {
  iter_n: number;
  summary: string;
  diagnosis_root_cause: string;
  last_pick: { strategy?: string; target?: string; rationale?: string };
  last_delta: number;
  next_hypothesis: string;
  plateau_pressure: number;
  extras: Record<string, unknown>;
}

// Payload of a `discovery_finding` event (one row per finding from D2).
export interface DiscoveryFindingPayload {
  finding_id: string;
  query: string;
  source_url: string;
  title: string;
  authority_score: number; // 0..1
  authority_components?: {
    citations?: number;
    venue_tier?: string;
    recency_years?: number;
    has_code?: boolean;
  };
  excerpt?: string;
}

// Payload of a `strategy_proposed` event.
export interface StrategyProposalPayload {
  proposal_id: string;
  name: string;
  description: string;
  source_urls: string[];
  authority_score: number;
  estimated_effort: "atomic" | "composed" | "novel-code";
  pseudocode: string;
  status: "pending" | "auto_injected" | "user_approved" | "rejected";
}

// Payload of a `rubric_evolution_pending` event (already emitted by Phase 8).
export interface RubricPendingPayload {
  proposed_rubric: { criteria: RubricCriterion[] };
  rationale?: string;
  trigger?: string;
}

// Payload of a `rubric_evolved` event (Phase 4 gentle / Phase 8 radical).
export interface RubricEvolvedPayload {
  version_id: string;
  parent_version_id: string | null;
  generated_from: string;
  layer: number;
  diff?: Record<string, unknown>;
}

// Used by NodeDetailPanel anchor inspector. Persisted in
// lineage_nodes.eval_metadata_json by the Phase 3 council evaluator.
export interface AnchorUsage {
  input: string;
  output: string;
  scores: Record<string, number>;
}
```

- [ ] **Step 2: Verify types compile**

```bash
cd escalon-web && npm run build 2>&1 | tail -20
```

Expected: build passes (no type errors).

- [ ] **Step 3: Commit**

```bash
git add escalon-web/src/lib/types.ts
git commit -m "feat(types): rail/event/rubric types for P11 viewer"
```

---

### Task 6: Extend `api.ts` with new endpoints

**Files:** `escalon-web/src/lib/api.ts`

- [ ] **Step 1: Add new types import + methods**

Edit `escalon-web/src/lib/api.ts`. Update the imports at line 4-15:

```typescript
import type {
  DatasetMatch,
  DirectiveSubmit,
  LineageNode,
  LoopBlock,
  LoopConfig,
  LoopEvent,
  LoopListEntry,
  LoopResult,
  LoopStatus,
  NodeDetail,
  ReferenceAgent,
  RubricCriterion,
  RubricVersion,
} from "./types";
```

Then inside the `export const api = { ... }` object, before the closing brace (around line 132), add (these must be inside the object literal, comma-separated):

```typescript
  // ── viewer rails (P11) ─────────────────────────────────
  getBlocks(loopId: string) {
    return http<{ loop_id: string; blocks: LoopBlock[] }>(
      "GET",
      `/api/loops/${loopId}/blocks`,
    );
  },
  getRubricVersions(loopId: string) {
    return http<{ loop_id: string; versions: RubricVersion[] }>(
      "GET",
      `/api/loops/${loopId}/rubric/versions`,
    );
  },
  approveRubric(loopId: string, body?: { rubric?: { criteria: RubricCriterion[] }; rationale?: string }) {
    return http<{ ok: true; approved: true }>(
      "POST",
      `/api/loops/${loopId}/rubric/approve`,
      body ?? {},
    );
  },
  rejectRubric(loopId: string) {
    return http<{ ok: true; approved: false }>(
      "POST",
      `/api/loops/${loopId}/rubric/reject`,
    );
  },
  editRubric(
    loopId: string,
    body: { rubric: { criteria: RubricCriterion[] }; rationale?: string },
  ) {
    return http<{ ok: true; approved: true; new_version_id: string }>(
      "POST",
      `/api/loops/${loopId}/rubric/edit`,
      body,
    );
  },
```

- [ ] **Step 2: Verify build**

```bash
cd escalon-web && npm run build 2>&1 | tail -20
```

Expected: build passes.

- [ ] **Step 3: Commit**

```bash
git add escalon-web/src/lib/api.ts
git commit -m "feat(api-client): blocks/rubric/versions/approve/reject/edit"
```

---

## Phase 3 — Dynamic block list

### Task 7: `useLoopBlocks` hook + replace `DEFAULT_TARGETS` in LoopViewer

**Files:**
- Create: `escalon-web/src/lib/loop-blocks.ts`
- Modify: `escalon-web/src/routes/LoopViewer.tsx:276` (remove `DEFAULT_TARGETS` constant) and the `<div className="tag-list">` that maps over it

- [ ] **Step 1: Write the hook**

Create `escalon-web/src/lib/loop-blocks.ts`:

```typescript
// useLoopBlocks — fetches the dynamic block id list for a loop.
// Cached per-mount; no SWR dependency. Loops don't change blocks mid-run, so
// this is fetched once on mount and reused.

import { useEffect, useState } from "react";
import { api } from "./api";
import type { LoopBlock } from "./types";

const FALLBACK: LoopBlock[] = [
  { id: "planner" },
  { id: "coder" },
  { id: "tester" },
  { id: "captioner" },
  { id: "react_agent" },
];

export function useLoopBlocks(loopId: string | null | undefined): {
  blocks: LoopBlock[];
  loading: boolean;
  error: string | null;
} {
  const [blocks, setBlocks] = useState<LoopBlock[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!loopId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api.getBlocks(loopId)
      .then((res) => {
        if (cancelled) return;
        if (res.blocks.length === 0) {
          // Reference-agent loops persisted before the dynamic spec — fall
          // back to the legacy hardcoded list so old loops still render
          // sensible chips.
          setBlocks(FALLBACK);
        } else {
          setBlocks(res.blocks);
        }
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
        setBlocks(FALLBACK);
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [loopId]);

  return { blocks, loading, error };
}
```

- [ ] **Step 2: Wire it into LoopViewer**

Edit `escalon-web/src/routes/LoopViewer.tsx`:

1. Add the import at the top with other lib imports:

```typescript
import { useLoopBlocks } from "../lib/loop-blocks";
```

2. Delete line 276:

```typescript
const DEFAULT_TARGETS = ["planner", "coder", "tester", "captioner", "react_agent"];
```

3. Inside the main `LoopViewer` component (around line 400 where `useState("coder")` is), add the blocks hook. Replace:

```typescript
  const [target, setTarget] = useState("coder");
```

with:

```typescript
  const { blocks: loopBlocks } = useLoopBlocks(loopId);
  const [target, setTarget] = useState<string>("");
  // Default the target to the first available block once we have them.
  useEffect(() => {
    if (!target && loopBlocks.length > 0) {
      setTarget(loopBlocks[0].id);
    }
  }, [loopBlocks, target]);
```

> If `useEffect` is not already imported in this file, add it to the React import: `import { useEffect, useMemo, useRef, useState } from "react";`

4. Replace the `DEFAULT_TARGETS.map(...)` chip-list (around line 712) with `loopBlocks.map(...)`:

```typescript
                <div className="tag-list">
                  {loopBlocks.map((b) => (
                    <span
                      key={b.id}
                      className={`tag ${b.id === target ? "selected" : ""}`}
                      onClick={() => setTarget(b.id)}
                    >
                      {b.id}
                    </span>
                  ))}
                </div>
```

- [ ] **Step 3: Build + smoke-test**

```bash
cd escalon-web && npm run build 2>&1 | tail -20
```

Expected: build passes.

Visual smoke (manual): start backend + frontend, navigate to an existing reference-agent loop, confirm chips render (fallback list). Then create a custom-described loop, confirm chips reflect `agent_spec_json.blocks`. (Skip if no live backend handy — the unit test in next step covers wiring.)

- [ ] **Step 4: Add a vitest for the hook**

Create `escalon-web/src/lib/loop-blocks.test.ts`:

```typescript
import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { useLoopBlocks } from "./loop-blocks";

const fetchMock = vi.fn();
beforeEach(() => {
  global.fetch = fetchMock as unknown as typeof fetch;
});
afterEach(() => {
  vi.resetAllMocks();
});

describe("useLoopBlocks", () => {
  it("returns blocks from the API", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      text: async () =>
        JSON.stringify({
          loop_id: "loop-1",
          blocks: [{ id: "stylist" }, { id: "punchline" }],
        }),
    });
    const { result } = renderHook(() => useLoopBlocks("loop-1"));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.blocks.map((b) => b.id)).toEqual(["stylist", "punchline"]);
  });

  it("falls back to legacy targets when the API returns []", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      text: async () => JSON.stringify({ loop_id: "loop-2", blocks: [] }),
    });
    const { result } = renderHook(() => useLoopBlocks("loop-2"));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.blocks.map((b) => b.id)).toEqual([
      "planner", "coder", "tester", "captioner", "react_agent",
    ]);
  });

  it("falls back when the API errors", async () => {
    fetchMock.mockResolvedValueOnce({ ok: false, status: 500, text: async () => "" });
    const { result } = renderHook(() => useLoopBlocks("loop-3"));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error).toBeTruthy();
    expect(result.current.blocks.length).toBe(5);
  });
});
```

Run: `cd escalon-web && npx vitest run src/lib/loop-blocks.test.ts`

Expected: 3 passed. If `@testing-library/react` is not yet installed, install it and `vitest`:

```bash
cd escalon-web && npm install --save-dev @testing-library/react @testing-library/jest-dom jsdom
```

If the project's vitest config does not yet enable jsdom, edit `escalon-web/vite.config.ts` `test` block to add `environment: "jsdom"`. (If the test infra is missing entirely, document that here and skip; the integration-level smoke at the end of this plan still covers the wiring.)

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/lib/loop-blocks.ts escalon-web/src/lib/loop-blocks.test.ts escalon-web/src/routes/LoopViewer.tsx
git commit -m "feat(viewer): dynamic block list via useLoopBlocks (replaces DEFAULT_TARGETS)"
```

---

## Phase 4 — Research notes rail

### Task 8: `ResearchNotesRail` component

**Files:**
- Create: `escalon-web/src/components/viewer/ResearchNotesRail.tsx`
- Modify: `escalon-web/src/routes/LoopViewer.tsx` to mount it inside `<aside className="viewer-rail">` between the existing "events" and "current best" sections

**Layout:** A rail section that shows two sub-sections:
- **reflections** — one row per `reflection_emitted` event, newest first. Each row: `iter N` badge, summary, hypothesis on hover/expand, plateau pressure pill if ≥1.
- **discoveries** — grouped by `discovery_started → discovery_finding(s) → discovery_completed`. Each query block shows the query string, then findings as cards (title, source link, authority bar). Then any `strategy_proposed` events.

When P9 hasn't shipped, the discoveries section renders a single muted "no discovery findings yet" line.

- [ ] **Step 1: Component file**

Create `escalon-web/src/components/viewer/ResearchNotesRail.tsx`:

```typescript
// Research notes rail — renders D1 reflections + D2 discovery findings/proposals.
// Spec §4.10, §4.11. Reads from the live event stream passed down from LoopViewer.

import { Pill } from "../primitives";
import { fmtTime } from "../../lib/time";
import type {
  DiscoveryFindingPayload,
  LoopEvent,
  ReflectionNotePayload,
  StrategyProposalPayload,
} from "../../lib/types";

interface Props {
  events: LoopEvent[];
}

interface DiscoveryGroup {
  query: string | null;
  startedTs: string;
  findings: DiscoveryFindingPayload[];
  completed: boolean;
}

export function ResearchNotesRail({ events }: Props) {
  const reflections: { ts: string; payload: ReflectionNotePayload }[] = [];
  const discoveryGroups: DiscoveryGroup[] = [];
  const proposals: { ts: string; payload: StrategyProposalPayload }[] = [];

  for (const e of events) {
    if (e.kind === "reflection_emitted") {
      reflections.push({ ts: e.ts, payload: e.data as unknown as ReflectionNotePayload });
    } else if (e.kind === "discovery_started") {
      discoveryGroups.push({
        query: (e.data as { query?: string }).query ?? null,
        startedTs: e.ts,
        findings: [],
        completed: false,
      });
    } else if (e.kind === "discovery_finding") {
      const last = discoveryGroups[discoveryGroups.length - 1];
      if (last) last.findings.push(e.data as unknown as DiscoveryFindingPayload);
    } else if (e.kind === "discovery_completed") {
      const last = discoveryGroups[discoveryGroups.length - 1];
      if (last) last.completed = true;
    } else if (e.kind === "strategy_proposed") {
      proposals.push({ ts: e.ts, payload: e.data as unknown as StrategyProposalPayload });
    }
  }

  // Newest first
  reflections.reverse();
  const groupsRev = [...discoveryGroups].reverse();
  proposals.reverse();

  const muted: React.CSSProperties = {
    color: "var(--color-text-faint)",
    fontFamily: "var(--font-mono)",
    fontSize: 11,
  };

  return (
    <div className="rail-section">
      <h3 className="title">research notes <span className="count">{reflections.length + groupsRev.length + proposals.length}</span></h3>

      <div style={{ marginBottom: 12 }}>
        <div style={{ fontSize: 10, color: "var(--color-text-muted)", marginBottom: 4, letterSpacing: 0.4 }}>REFLECTIONS</div>
        {reflections.length === 0 ? (
          <div style={muted}>no reflections yet</div>
        ) : (
          reflections.map((r, i) => (
            <details key={i} style={{ marginBottom: 6 }}>
              <summary style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                <Pill variant="muted">iter {r.payload.iter_n}</Pill>
                {r.payload.plateau_pressure >= 1 && (
                  <Pill variant="warn">plateau {r.payload.plateau_pressure}</Pill>
                )}
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-secondary)" }}>
                  {r.payload.summary}
                </span>
              </summary>
              <div style={{ marginTop: 6, padding: "6px 10px", borderLeft: "2px solid var(--color-border)", fontSize: 10.5, fontFamily: "var(--font-mono)", color: "var(--color-text-muted)", lineHeight: 1.55 }}>
                <div><span style={{ color: "var(--color-text-faint)" }}>diagnosis</span>: {r.payload.diagnosis_root_cause}</div>
                <div><span style={{ color: "var(--color-text-faint)" }}>next</span>: {r.payload.next_hypothesis}</div>
                <div style={{ marginTop: 4, color: "var(--color-text-faint)", fontSize: 10 }}>{fmtTime(r.ts)}</div>
              </div>
            </details>
          ))
        )}
      </div>

      <div style={{ marginBottom: 12 }}>
        <div style={{ fontSize: 10, color: "var(--color-text-muted)", marginBottom: 4, letterSpacing: 0.4 }}>DISCOVERIES</div>
        {groupsRev.length === 0 ? (
          <div style={muted}>no discovery findings yet</div>
        ) : (
          groupsRev.map((g, i) => (
            <details key={i} style={{ marginBottom: 8 }} open={!g.completed}>
              <summary style={{ cursor: "pointer", fontFamily: "var(--font-mono)", fontSize: 11 }}>
                <Pill variant={g.completed ? "muted" : "accent"}>
                  {g.completed ? "done" : "searching…"}
                </Pill>{" "}
                <span style={{ color: "var(--color-text-secondary)" }}>{g.query ?? "(no query)"}</span>{" "}
                <span style={{ color: "var(--color-text-faint)" }}>· {g.findings.length} findings</span>
              </summary>
              <div style={{ marginTop: 6, paddingLeft: 10, borderLeft: "2px solid var(--color-border)" }}>
                {g.findings.map((f) => (
                  <div key={f.finding_id} style={{ marginBottom: 8 }}>
                    <div style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>
                      <a href={f.source_url} target="_blank" rel="noopener noreferrer">{f.title}</a>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 2 }}>
                      <AuthorityBar score={f.authority_score} />
                      <span style={{ fontFamily: "var(--font-mono)", fontSize: 10, color: "var(--color-text-muted)" }}>
                        {f.authority_score.toFixed(2)}
                      </span>
                    </div>
                    {f.excerpt && (
                      <div style={{ fontSize: 10.5, color: "var(--color-text-muted)", marginTop: 2 }}>{f.excerpt}</div>
                    )}
                  </div>
                ))}
              </div>
            </details>
          ))
        )}
      </div>

      <div>
        <div style={{ fontSize: 10, color: "var(--color-text-muted)", marginBottom: 4, letterSpacing: 0.4 }}>PROPOSALS</div>
        {proposals.length === 0 ? (
          <div style={muted}>no proposals yet</div>
        ) : (
          proposals.map((p, i) => (
            <details key={i} style={{ marginBottom: 6 }}>
              <summary style={{ cursor: "pointer", display: "flex", gap: 6, alignItems: "center" }}>
                <Pill variant={p.payload.status === "auto_injected" ? "mint" : p.payload.status === "rejected" ? "warn" : "accent"}>
                  {p.payload.status}
                </Pill>
                <span style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>{p.payload.name}</span>
                <span style={{ fontSize: 10, color: "var(--color-text-faint)" }}>
                  · {p.payload.estimated_effort} · {p.payload.authority_score.toFixed(2)}
                </span>
              </summary>
              <div style={{ marginTop: 6, padding: "6px 10px", borderLeft: "2px solid var(--color-border)", fontSize: 10.5, fontFamily: "var(--font-mono)", color: "var(--color-text-muted)", lineHeight: 1.55 }}>
                <div>{p.payload.description}</div>
                {p.payload.pseudocode && (
                  <pre style={{ marginTop: 6, fontSize: 10, color: "var(--color-text-secondary)", whiteSpace: "pre-wrap" }}>{p.payload.pseudocode}</pre>
                )}
                {p.payload.source_urls.length > 0 && (
                  <div style={{ marginTop: 4 }}>
                    {p.payload.source_urls.map((u) => (
                      <a key={u} href={u} target="_blank" rel="noopener noreferrer" style={{ marginRight: 8, fontSize: 10 }}>{shortUrl(u)}</a>
                    ))}
                  </div>
                )}
              </div>
            </details>
          ))
        )}
      </div>
    </div>
  );
}

function AuthorityBar({ score }: { score: number }) {
  const clamped = Math.max(0, Math.min(1, score));
  return (
    <div style={{ width: 60, height: 4, background: "var(--color-border)", borderRadius: 2 }}>
      <div style={{
        width: `${clamped * 100}%`,
        height: "100%",
        background: clamped > 0.66 ? "var(--color-status-accepted)" : clamped > 0.33 ? "var(--color-accent)" : "var(--color-text-faint)",
        borderRadius: 2,
      }} />
    </div>
  );
}

function shortUrl(u: string): string {
  try {
    const url = new URL(u);
    return url.host + (url.pathname.length > 30 ? url.pathname.slice(0, 27) + "…" : url.pathname);
  } catch {
    return u.slice(0, 40);
  }
}
```

> **Pill variants:** the existing `primitives.tsx` exports a `Pill` component with `variant` of `"muted" | "accent" | "warn" | "mint"`. If a variant is missing, fall back to `"muted"`. Verify in `escalon-web/src/components/primitives.tsx` before wiring.

- [ ] **Step 2: Mount in LoopViewer**

Edit `escalon-web/src/routes/LoopViewer.tsx`. Add the import at the top:

```typescript
import { ResearchNotesRail } from "../components/viewer/ResearchNotesRail";
```

Inside the `<aside className="viewer-rail">` (around line 588), insert the new section AFTER the "events" rail-section closing `</div>` and BEFORE the "current best" rail-section opening `<div className="rail-section">` (around line 633):

```tsx
          <ResearchNotesRail events={events} />
```

- [ ] **Step 3: Build**

```bash
cd escalon-web && npm run build 2>&1 | tail -10
```

Expected: build passes.

- [ ] **Step 4: Vitest for the rail**

Create `escalon-web/src/components/viewer/ResearchNotesRail.test.tsx`:

```typescript
import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { ResearchNotesRail } from "./ResearchNotesRail";
import type { LoopEvent } from "../../lib/types";

function ev(kind: LoopEvent["kind"], data: Record<string, unknown>, seq = 1, ts = "2026-04-25T12:00:00Z"): LoopEvent {
  return { sequence_id: seq, ts, kind, data };
}

describe("ResearchNotesRail", () => {
  it("renders empty state when no events", () => {
    const { container } = render(<ResearchNotesRail events={[]} />);
    expect(container.textContent).toContain("no reflections yet");
    expect(container.textContent).toContain("no discovery findings yet");
    expect(container.textContent).toContain("no proposals yet");
  });

  it("renders reflections newest first with plateau pill", () => {
    const events: LoopEvent[] = [
      ev("reflection_emitted", { iter_n: 1, summary: "first", diagnosis_root_cause: "x", last_pick: {}, last_delta: 0, next_hypothesis: "n", plateau_pressure: 0, extras: {} }, 1),
      ev("reflection_emitted", { iter_n: 2, summary: "second", diagnosis_root_cause: "y", last_pick: {}, last_delta: 0, next_hypothesis: "m", plateau_pressure: 2, extras: {} }, 2),
    ];
    const { container } = render(<ResearchNotesRail events={events} />);
    const txt = container.textContent ?? "";
    expect(txt.indexOf("second")).toBeLessThan(txt.indexOf("first"));
    expect(txt).toContain("plateau 2");
  });

  it("groups discovery findings under their query", () => {
    const events: LoopEvent[] = [
      ev("discovery_started", { query: "anchoring bias mitigation" }, 1),
      ev("discovery_finding", { finding_id: "f1", query: "q", source_url: "https://x.com/a", title: "Paper A", authority_score: 0.8 }, 2),
      ev("discovery_finding", { finding_id: "f2", query: "q", source_url: "https://x.com/b", title: "Paper B", authority_score: 0.4 }, 3),
      ev("discovery_completed", {}, 4),
    ];
    const { container } = render(<ResearchNotesRail events={events} />);
    expect(container.textContent).toContain("anchoring bias mitigation");
    expect(container.textContent).toContain("Paper A");
    expect(container.textContent).toContain("2 findings");
  });

  it("renders proposals with status pill", () => {
    const events: LoopEvent[] = [
      ev("strategy_proposed", { proposal_id: "p1", name: "evo_style_mutate", description: "d", source_urls: [], authority_score: 0.7, estimated_effort: "composed", pseudocode: "for ...", status: "auto_injected" }, 1),
    ];
    const { container } = render(<ResearchNotesRail events={events} />);
    expect(container.textContent).toContain("evo_style_mutate");
    expect(container.textContent).toContain("auto_injected");
  });
});
```

Run: `cd escalon-web && npx vitest run src/components/viewer/ResearchNotesRail.test.tsx`

Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/components/viewer/ResearchNotesRail.tsx escalon-web/src/components/viewer/ResearchNotesRail.test.tsx escalon-web/src/routes/LoopViewer.tsx
git commit -m "feat(viewer): research notes rail (reflections + discoveries + proposals)"
```

---

## Phase 5 — Rubric rail

### Task 9: `RubricDiff` pure component

**Files:** `escalon-web/src/components/viewer/RubricDiff.tsx`

A side-by-side criterion diff. Pure / no fetching.

- [ ] **Step 1: Component**

Create `escalon-web/src/components/viewer/RubricDiff.tsx`:

```typescript
import type { RubricCriterion } from "../../lib/types";

interface Props {
  before: RubricCriterion[];
  after: RubricCriterion[];
}

interface Row {
  name: string;
  before?: RubricCriterion;
  after?: RubricCriterion;
  status: "added" | "removed" | "modified" | "unchanged";
}

function buildRows(before: RubricCriterion[], after: RubricCriterion[]): Row[] {
  const beforeMap = new Map(before.map((c) => [c.name, c]));
  const afterMap = new Map(after.map((c) => [c.name, c]));
  const names = new Set([...beforeMap.keys(), ...afterMap.keys()]);
  const rows: Row[] = [];
  for (const n of names) {
    const b = beforeMap.get(n);
    const a = afterMap.get(n);
    let status: Row["status"];
    if (!b) status = "added";
    else if (!a) status = "removed";
    else if (b.description !== a.description || b.weight !== a.weight) status = "modified";
    else status = "unchanged";
    rows.push({ name: n, before: b, after: a, status });
  }
  // Stable-ish ordering: changed rows first, then unchanged
  rows.sort((x, y) => {
    const order = { added: 0, modified: 1, removed: 2, unchanged: 3 };
    return order[x.status] - order[y.status] || x.name.localeCompare(y.name);
  });
  return rows;
}

export function RubricDiff({ before, after }: Props) {
  const rows = buildRows(before, after);
  return (
    <div className="rubric-diff" style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>
      {rows.map((r) => (
        <div key={r.name} style={{
          display: "grid",
          gridTemplateColumns: "100px 1fr 1fr",
          gap: 6,
          padding: "4px 0",
          borderBottom: "1px solid var(--color-border)",
        }}>
          <div style={{ color: statusColor(r.status), textTransform: "uppercase", fontSize: 10 }}>
            {r.name} {r.status !== "unchanged" && `· ${r.status}`}
          </div>
          <div style={{ color: "var(--color-text-muted)", textDecoration: r.status === "removed" ? "line-through" : "none" }}>
            {r.before
              ? `(${r.before.weight.toFixed(2)}) ${r.before.description}`
              : "—"}
          </div>
          <div style={{ color: r.status === "added" ? "var(--color-status-accepted)" : "var(--color-text-secondary)" }}>
            {r.after
              ? `(${r.after.weight.toFixed(2)}) ${r.after.description}`
              : "—"}
          </div>
        </div>
      ))}
    </div>
  );
}

function statusColor(s: Row["status"]): string {
  if (s === "added") return "var(--color-status-accepted)";
  if (s === "removed") return "var(--color-status-rejected)";
  if (s === "modified") return "var(--color-accent)";
  return "var(--color-text-faint)";
}
```

- [ ] **Step 2: Vitest**

Create `escalon-web/src/components/viewer/RubricDiff.test.tsx`:

```typescript
import { describe, it, expect } from "vitest";
import { render } from "@testing-library/react";
import { RubricDiff } from "./RubricDiff";

describe("RubricDiff", () => {
  it("marks added/removed/modified", () => {
    const before = [
      { name: "clarity", description: "x", weight: 0.5 },
      { name: "brevity", description: "y", weight: 0.5 },
    ];
    const after = [
      { name: "clarity", description: "x", weight: 0.6 },
      { name: "novelty", description: "z", weight: 0.4 },
    ];
    const { container } = render(<RubricDiff before={before} after={after} />);
    const txt = container.textContent ?? "";
    expect(txt).toContain("novelty");
    expect(txt).toContain("added");
    expect(txt).toContain("brevity");
    expect(txt).toContain("removed");
    expect(txt).toContain("clarity");
    expect(txt).toContain("modified");
  });
});
```

Run: `cd escalon-web && npx vitest run src/components/viewer/RubricDiff.test.tsx`

Expected: 1 passed.

- [ ] **Step 3: Commit**

```bash
git add escalon-web/src/components/viewer/RubricDiff.tsx escalon-web/src/components/viewer/RubricDiff.test.tsx
git commit -m "feat(viewer): RubricDiff pure side-by-side component"
```

---

### Task 10: `useRubricVersions` hook with event-driven invalidation

**Files:** `escalon-web/src/lib/rubric-versions.ts`

- [ ] **Step 1: Hook**

Create `escalon-web/src/lib/rubric-versions.ts`:

```typescript
// useRubricVersions — fetches + maintains rubric history.
// Refetches whenever a `rubric_evolved` event arrives in the live stream.

import { useEffect, useState } from "react";
import { api } from "./api";
import type { LoopEvent, RubricVersion } from "./types";

export function useRubricVersions(
  loopId: string | null | undefined,
  events: LoopEvent[],
): { versions: RubricVersion[]; loading: boolean; error: string | null } {
  const [versions, setVersions] = useState<RubricVersion[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Number of `rubric_evolved` events seen → trigger refetch when it grows.
  const evolvedCount = events.filter((e) => e.kind === "rubric_evolved").length;

  useEffect(() => {
    if (!loopId) return;
    let cancelled = false;
    setLoading(true);
    api.getRubricVersions(loopId)
      .then((res) => {
        if (cancelled) return;
        setVersions(res.versions);
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [loopId, evolvedCount]);

  return { versions, loading, error };
}
```

- [ ] **Step 2: Commit (no test yet — covered by RubricRail integration test)**

```bash
git add escalon-web/src/lib/rubric-versions.ts
git commit -m "feat(viewer): useRubricVersions hook with rubric_evolved invalidation"
```

---

### Task 11: `RubricRail` component

**Files:**
- Create: `escalon-web/src/components/viewer/RubricRail.tsx`
- Modify: `escalon-web/src/routes/LoopViewer.tsx` to mount it

- [ ] **Step 1: Component**

Create `escalon-web/src/components/viewer/RubricRail.tsx`:

```typescript
// Rubric rail — current criteria + drift bars + version history with diff.
// Spec §4.11.

import { useMemo, useState } from "react";
import { Pill } from "../primitives";
import { RubricDiff } from "./RubricDiff";
import { useRubricVersions } from "../../lib/rubric-versions";
import type { LoopEvent, RubricCriterion, RubricVersion } from "../../lib/types";

interface Props {
  loopId: string;
  events: LoopEvent[];
}

export function RubricRail({ loopId, events }: Props) {
  const { versions, loading } = useRubricVersions(loopId, events);
  const current: RubricVersion | null = versions.length > 0 ? versions[versions.length - 1] : null;

  const [compareWithIdx, setCompareWithIdx] = useState<number | null>(
    versions.length >= 2 ? versions.length - 2 : null,
  );

  // Sync the compare index when a new version arrives so the latest diff is shown.
  useMemo(() => {
    if (versions.length >= 2 && compareWithIdx === null) {
      setCompareWithIdx(versions.length - 2);
    }
  }, [versions.length, compareWithIdx]);

  if (loading) {
    return (
      <div className="rail-section">
        <h3 className="title">rubric <span className="count">…</span></h3>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-faint)" }}>loading…</div>
      </div>
    );
  }

  if (!current) {
    return (
      <div className="rail-section">
        <h3 className="title">rubric <span className="count">0</span></h3>
        <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-faint)" }}>no rubric versions yet</div>
      </div>
    );
  }

  const drift = current.council_drift_summary ?? {};

  return (
    <div className="rail-section">
      <h3 className="title">
        rubric <span className="count">v{versions.length - 1}</span>{" "}
        <span style={{ fontSize: 10, color: "var(--color-text-faint)", marginLeft: 6 }}>
          {current.generated_from} · L{current.layer_introduced}
        </span>
      </h3>

      <div style={{ marginBottom: 12 }}>
        {current.criteria.map((c) => (
          <CriterionRow key={c.name} c={c} drift={drift[c.name]} />
        ))}
      </div>

      {versions.length >= 2 && (
        <details>
          <summary style={{ cursor: "pointer", fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-secondary)" }}>
            history · {versions.length} versions
          </summary>
          <div style={{ marginTop: 8 }}>
            <select
              value={compareWithIdx ?? versions.length - 2}
              onChange={(e) => setCompareWithIdx(parseInt(e.target.value, 10))}
              style={{ marginBottom: 8, fontFamily: "var(--font-mono)", fontSize: 11 }}
            >
              {versions.slice(0, -1).map((v, i) => (
                <option key={v.id} value={i}>
                  compare with v{i} · {v.generated_from} · L{v.layer_introduced}
                </option>
              ))}
            </select>
            <RubricDiff
              before={versions[compareWithIdx ?? 0].criteria}
              after={current.criteria}
            />
          </div>
        </details>
      )}
    </div>
  );
}

function CriterionRow({ c, drift }: { c: RubricCriterion; drift: number | undefined }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "4px 0", borderBottom: "1px solid var(--color-border)" }}>
      <div style={{ minWidth: 80, fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-secondary)" }}>{c.name}</div>
      <Pill variant="muted">w={c.weight.toFixed(2)}</Pill>
      <div style={{ flex: 1, fontSize: 10.5, fontFamily: "var(--font-mono)", color: "var(--color-text-muted)", lineHeight: 1.45 }}>{c.description}</div>
      {typeof drift === "number" && (
        <DriftBar drift={drift} />
      )}
    </div>
  );
}

function DriftBar({ drift }: { drift: number }) {
  const abs = Math.min(Math.abs(drift) / 1.5, 1); // saturate at Δ=1.5
  const variant = abs > 0.66 ? "warn" : abs > 0.33 ? "accent" : "muted";
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
      <Pill variant={variant}>Δ{drift >= 0 ? "+" : ""}{drift.toFixed(2)}</Pill>
      <div style={{ width: 40, height: 3, background: "var(--color-border)", borderRadius: 2 }}>
        <div style={{ width: `${abs * 100}%`, height: "100%", background: "var(--color-accent)", borderRadius: 2 }} />
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Mount in LoopViewer**

Edit `escalon-web/src/routes/LoopViewer.tsx`. Add import:

```typescript
import { RubricRail } from "../components/viewer/RubricRail";
```

Mount it after `ResearchNotesRail` and before "current best":

```tsx
          <ResearchNotesRail events={events} />
          {loopId && <RubricRail loopId={loopId} events={events} />}
```

- [ ] **Step 3: Build**

```bash
cd escalon-web && npm run build 2>&1 | tail -10
```

Expected: build passes.

- [ ] **Step 4: Vitest for the rail**

Create `escalon-web/src/components/viewer/RubricRail.test.tsx`:

```typescript
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, waitFor } from "@testing-library/react";
import { RubricRail } from "./RubricRail";

const fetchMock = vi.fn();
beforeEach(() => { global.fetch = fetchMock as unknown as typeof fetch; });
afterEach(() => { vi.resetAllMocks(); });

function fetchOk(payload: unknown) {
  return { ok: true, text: async () => JSON.stringify(payload) };
}

describe("RubricRail", () => {
  it("renders current rubric criteria", async () => {
    fetchMock.mockResolvedValueOnce(fetchOk({
      loop_id: "l1",
      versions: [{
        id: "v0", parent_version_id: null, layer_introduced: 0,
        criteria: [{ name: "clarity", description: "is it clear", weight: 1.0 }],
        generated_from: "initial", council_drift_summary: null, created_at: null,
      }],
    }));
    const { container } = render(<RubricRail loopId="l1" events={[]} />);
    await waitFor(() => expect(container.textContent).toContain("clarity"));
    expect(container.textContent).toContain("v0");
  });

  it("shows history dropdown when ≥2 versions", async () => {
    fetchMock.mockResolvedValueOnce(fetchOk({
      loop_id: "l1",
      versions: [
        { id: "v0", parent_version_id: null, layer_introduced: 0, criteria: [{ name: "x", description: "a", weight: 1 }], generated_from: "initial", council_drift_summary: null, created_at: null },
        { id: "v1", parent_version_id: "v0", layer_introduced: 2, criteria: [{ name: "x", description: "b", weight: 1 }], generated_from: "evolve_gentle", council_drift_summary: null, created_at: null },
      ],
    }));
    const { container } = render(<RubricRail loopId="l1" events={[]} />);
    await waitFor(() => expect(container.textContent).toContain("history"));
    expect(container.textContent).toContain("evolve_gentle");
  });
});
```

Run: `cd escalon-web && npx vitest run src/components/viewer/RubricRail.test.tsx`

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/components/viewer/RubricRail.tsx escalon-web/src/components/viewer/RubricRail.test.tsx escalon-web/src/routes/LoopViewer.tsx
git commit -m "feat(viewer): rubric rail (current criteria + drift bars + version history)"
```

---

## Phase 6 — Plateau modal

### Task 12: `PlateauModal` component

**Files:**
- Create: `escalon-web/src/components/viewer/PlateauModal.tsx`
- Modify: `escalon-web/src/routes/LoopViewer.tsx` to detect `rubric_evolution_pending` and mount the modal

The modal mounts when the latest event of kind `rubric_evolution_pending` has not yet been resolved (no later `rubric_evolved`, `rubric_evolution_rejected`, or `loop_resumed{reason: rubric_*}` event with a higher sequence_id). Three buttons: approve / reject / edit. Edit reveals an inline criterion editor.

- [ ] **Step 1: Component**

Create `escalon-web/src/components/viewer/PlateauModal.tsx`:

```typescript
// Plateau modal — shown when a radical rubric proposal is pending user decision.
// Spec §4.10. Three actions: approve / reject / edit.

import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pill } from "../primitives";
import { RubricDiff } from "./RubricDiff";
import { api } from "../../lib/api";
import type { LoopEvent, RubricCriterion, RubricPendingPayload } from "../../lib/types";

interface Props {
  loopId: string;
  events: LoopEvent[];
  currentRubric: RubricCriterion[]; // from latest version
  onClosed?: () => void;
}

interface PendingState {
  proposed: RubricCriterion[];
  rationale?: string;
  trigger?: string;
  pendingSeq: number;
}

function findPending(events: LoopEvent[]): PendingState | null {
  // Walk forward; remember the latest pending; clear it if a resolving event
  // arrives after it.
  let pending: PendingState | null = null;
  for (const e of events) {
    if (e.kind === "rubric_evolution_pending") {
      const p = e.data as unknown as RubricPendingPayload;
      if (p?.proposed_rubric?.criteria?.length) {
        pending = {
          proposed: p.proposed_rubric.criteria,
          rationale: p.rationale,
          trigger: p.trigger,
          pendingSeq: e.sequence_id,
        };
      }
    } else if (
      pending &&
      e.sequence_id > pending.pendingSeq &&
      (e.kind === "rubric_evolved" ||
        e.kind === "rubric_evolution_rejected" ||
        (e.kind === "loop_resumed" && typeof (e.data as { reason?: string }).reason === "string" && (e.data as { reason: string }).reason.startsWith("rubric_")))
    ) {
      pending = null;
    }
  }
  return pending;
}

export function PlateauModal({ loopId, events, currentRubric, onClosed }: Props) {
  const pending = useMemo(() => findPending(events), [events]);
  const [mode, setMode] = useState<"view" | "edit">("view");
  const [edited, setEdited] = useState<RubricCriterion[]>([]);
  const qc = useQueryClient();

  // Reset local edit state when a new proposal arrives.
  useEffect(() => {
    if (pending) {
      setMode("view");
      setEdited(pending.proposed.map((c) => ({ ...c })));
    }
  }, [pending?.pendingSeq]);

  const approveM = useMutation({
    mutationFn: () => api.approveRubric(loopId),
    onSuccess: () => { qc.invalidateQueries(); onClosed?.(); },
  });
  const rejectM = useMutation({
    mutationFn: () => api.rejectRubric(loopId),
    onSuccess: () => { qc.invalidateQueries(); onClosed?.(); },
  });
  const editM = useMutation({
    mutationFn: () => api.editRubric(loopId, { rubric: { criteria: edited } }),
    onSuccess: () => { qc.invalidateQueries(); onClosed?.(); },
  });

  if (!pending) return null;

  const inFlight = approveM.isPending || rejectM.isPending || editM.isPending;

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="plateau-modal-title"
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.55)",
        display: "flex", alignItems: "center", justifyContent: "center",
        zIndex: 100,
      }}
      onClick={(e) => { if (e.target === e.currentTarget) rejectM.mutate(); }}
    >
      <div style={{
        background: "var(--color-bg-card)", border: "1px solid var(--color-border)",
        padding: "24px 28px", maxWidth: 720, maxHeight: "80vh", overflow: "auto",
        borderRadius: 4, boxShadow: "0 8px 32px rgba(0,0,0,0.4)",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
          <Pill variant="warn">plateau</Pill>
          <h2 id="plateau-modal-title" style={{ margin: 0, fontSize: 16 }}>
            radical rubric proposal
          </h2>
        </div>

        {pending.rationale && (
          <div style={{ marginBottom: 12, fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-muted)", lineHeight: 1.55 }}>
            {pending.rationale}
          </div>
        )}

        {mode === "view" ? (
          <RubricDiff before={currentRubric} after={pending.proposed} />
        ) : (
          <RubricEditor edited={edited} setEdited={setEdited} />
        )}

        <div style={{ display: "flex", gap: 10, marginTop: 18, justifyContent: "flex-end" }}>
          {mode === "view" ? (
            <>
              <button className="btn-ghost" onClick={() => rejectM.mutate()} disabled={inFlight}>
                reject
              </button>
              <button className="btn-ghost" onClick={() => setMode("edit")} disabled={inFlight}>
                edit
              </button>
              <button className="btn-primary" onClick={() => approveM.mutate()} disabled={inFlight}>
                approve as-is
              </button>
            </>
          ) : (
            <>
              <button className="btn-ghost" onClick={() => setMode("view")} disabled={inFlight}>
                cancel edit
              </button>
              <button
                className="btn-primary"
                onClick={() => editM.mutate()}
                disabled={inFlight || edited.length === 0}
              >
                save + resume
              </button>
            </>
          )}
        </div>

        {(approveM.error || rejectM.error || editM.error) && (
          <div style={{ marginTop: 12, color: "var(--color-status-rejected)", fontFamily: "var(--font-mono)", fontSize: 11 }}>
            {String((approveM.error || rejectM.error || editM.error) as Error)}
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}

function RubricEditor({
  edited, setEdited,
}: {
  edited: RubricCriterion[];
  setEdited: (n: RubricCriterion[]) => void;
}) {
  const update = (i: number, patch: Partial<RubricCriterion>) => {
    const next = edited.slice();
    next[i] = { ...next[i], ...patch };
    setEdited(next);
  };
  const remove = (i: number) => setEdited(edited.filter((_, j) => j !== i));
  const add = () =>
    setEdited([...edited, { name: "new_criterion", description: "", weight: 0.1 }]);

  return (
    <div>
      {edited.map((c, i) => (
        <div key={i} style={{ display: "grid", gridTemplateColumns: "120px 1fr 80px 32px", gap: 6, marginBottom: 6 }}>
          <input
            value={c.name}
            onChange={(e) => update(i, { name: e.target.value })}
            style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}
            aria-label="criterion name"
          />
          <input
            value={c.description}
            onChange={(e) => update(i, { description: e.target.value })}
            style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}
            aria-label="criterion description"
          />
          <input
            type="number"
            min={0}
            max={1}
            step={0.05}
            value={c.weight}
            onChange={(e) => update(i, { weight: parseFloat(e.target.value) || 0 })}
            style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}
            aria-label="criterion weight"
          />
          <button onClick={() => remove(i)} aria-label="remove criterion" style={{ fontSize: 11 }}>×</button>
        </div>
      ))}
      <button onClick={add} className="btn-ghost" style={{ marginTop: 6, fontSize: 11 }}>+ add criterion</button>
    </div>
  );
}
```

> If the project does not already use `@tanstack/react-query`, the existing `LoopViewer.tsx` imports `useMutation` from somewhere — match it. If the file uses a custom hook instead, replace `useMutation`/`useQueryClient` with the same pattern (e.g. `useState` + a manual `setSubmitting` and call `api.X(...).then(onClosed)`). Verify with: `grep -n "useMutation\|useQueryClient" escalon-web/src/routes/LoopViewer.tsx`. If missing, refactor the modal to plain async handlers — no extra dep is required.

- [ ] **Step 2: Mount in LoopViewer**

Edit `escalon-web/src/routes/LoopViewer.tsx`. Add imports:

```typescript
import { PlateauModal } from "../components/viewer/PlateauModal";
import { useRubricVersions } from "../lib/rubric-versions";
```

Inside the main component, after the `useLoopBlocks`/`useRubricVersions` hooks are called:

```typescript
  const { versions: rubricVersions } = useRubricVersions(loopId, events);
  const currentRubricCriteria = rubricVersions.length > 0
    ? rubricVersions[rubricVersions.length - 1].criteria
    : [];
```

Then near the top of the JSX return (before the closing `</main>`), mount:

```tsx
        {loopId && (
          <PlateauModal
            loopId={loopId}
            events={events}
            currentRubric={currentRubricCriteria}
          />
        )}
```

> Note: `RubricRail` already calls `useRubricVersions`. Calling it twice is fine — both will deduplicate via the underlying fetch (browsers coalesce identical in-flight `fetch` only if you use a shared cache; here they will fetch twice on first mount but it's a single network round-trip's worth and doesn't cause correctness issues). If duplicate fetching matters in practice, lift the hook into a context. Out of scope for v0.

- [ ] **Step 3: Build**

```bash
cd escalon-web && npm run build 2>&1 | tail -10
```

Expected: build passes.

- [ ] **Step 4: Vitest**

Create `escalon-web/src/components/viewer/PlateauModal.test.tsx`:

```typescript
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { PlateauModal } from "./PlateauModal";
import type { LoopEvent } from "../../lib/types";

const fetchMock = vi.fn();
beforeEach(() => { global.fetch = fetchMock as unknown as typeof fetch; });
afterEach(() => { vi.resetAllMocks(); });

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return <QueryClientProvider client={qc}>{ui}</QueryClientProvider>;
}

const proposedCriteria = [
  { name: "clarity", description: "tighter", weight: 0.5 },
  { name: "novelty", description: "subverts", weight: 0.5 },
];
const currentCriteria = [
  { name: "clarity", description: "is it clear", weight: 1.0 },
];

const pendingEvent: LoopEvent = {
  sequence_id: 10,
  ts: "2026-04-25T12:00:00Z",
  kind: "rubric_evolution_pending",
  data: { proposed_rubric: { criteria: proposedCriteria }, rationale: "council drift on novelty" },
};

describe("PlateauModal", () => {
  it("renders nothing when no pending event", () => {
    const { container } = render(wrap(
      <PlateauModal loopId="l1" events={[]} currentRubric={currentCriteria} />,
    ));
    expect(container.textContent ?? "").not.toContain("radical rubric");
  });

  it("renders when a pending event exists", () => {
    render(wrap(
      <PlateauModal loopId="l1" events={[pendingEvent]} currentRubric={currentCriteria} />,
    ));
    expect(screen.getByText(/radical rubric proposal/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /approve as-is/i })).toBeTruthy();
    expect(screen.getByRole("button", { name: /reject/i })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^edit$/i })).toBeTruthy();
  });

  it("hides when a later resolving event exists", () => {
    const events: LoopEvent[] = [
      pendingEvent,
      { sequence_id: 11, ts: "2026-04-25T12:00:01Z", kind: "rubric_evolved", data: {} },
    ];
    const { container } = render(wrap(
      <PlateauModal loopId="l1" events={events} currentRubric={currentCriteria} />,
    ));
    expect(container.textContent ?? "").not.toContain("radical rubric");
  });

  it("approve calls POST /rubric/approve", async () => {
    fetchMock.mockResolvedValueOnce({ ok: true, text: async () => JSON.stringify({ ok: true, approved: true }) });
    render(wrap(
      <PlateauModal loopId="l1" events={[pendingEvent]} currentRubric={currentCriteria} />,
    ));
    fireEvent.click(screen.getByRole("button", { name: /approve as-is/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/loops/l1/rubric/approve");
    expect((init as RequestInit).method).toBe("POST");
  });

  it("edit mode → save calls POST /rubric/edit with edited criteria", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true, text: async () => JSON.stringify({ ok: true, approved: true, new_version_id: "vN" }),
    });
    render(wrap(
      <PlateauModal loopId="l1" events={[pendingEvent]} currentRubric={currentCriteria} />,
    ));
    fireEvent.click(screen.getByRole("button", { name: /^edit$/i }));
    fireEvent.click(screen.getByRole("button", { name: /save \+ resume/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/loops/l1/rubric/edit");
    const body = JSON.parse((init as RequestInit).body as string);
    expect(body.rubric.criteria).toHaveLength(2);
  });
});
```

Run: `cd escalon-web && npx vitest run src/components/viewer/PlateauModal.test.tsx`

Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add escalon-web/src/components/viewer/PlateauModal.tsx escalon-web/src/components/viewer/PlateauModal.test.tsx escalon-web/src/routes/LoopViewer.tsx
git commit -m "feat(viewer): plateau modal with approve/reject/edit"
```

---

## Phase 7 — Calibration anchor inspector

### Task 13: `CalibrationAnchorPopover` and NodeDetailPanel wiring

**Background:** the Phase 3 council evaluator persists which calibration items it consumed in `lineage_nodes.eval_metadata_json` under `anchors_used` (list of indices into `loop.calibration_set`) — see `src/escalon/eval/council.py:88-100` for where anchors are interpolated, and the engine writes `eval_metadata_json` per node. The viewer fetches both via `api.getNode(loopId, nodeId)` (returns `NodeDetail`) and a new `getCalibrationSet(loopId)` lookup. Calibration set is on `loop.calibration_set_json` — already persisted in Phase 1 of master plan.

**Files:**
- Create: `escalon-web/src/components/viewer/CalibrationAnchorPopover.tsx`
- Modify: `escalon-web/src/components/NodeDetailPanel.tsx` — add a button "anchors used: N" that triggers the popover
- Modify: `escalon-web/src/lib/types.ts` — extend `NodeDetail` with optional `eval_metadata: { anchors_used?: number[]; per_criterion_council?: Record<string, number>; per_criterion_rubric?: Record<string, number> }`
- Modify: `escalon-web/src/lib/api.ts` — add `getCalibrationSet(loopId)`
- Modify: `src/escalon/api/loops.py` — add `GET /api/loops/{id}/calibration-set` (read-only convenience; the data is already on the loops row)

> If `NodeDetail.eval_metadata` is already exposed, skip the type addition. Verify with `grep -n eval_metadata escalon-web/src/lib/types.ts`.

- [ ] **Step 1: Backend endpoint test**

Create `tests/api/test_calibration_set_endpoint.py`:

```python
"""GET /api/loops/{id}/calibration-set returns the persisted calibration set
used by the viewer's anchor inspector. Spec §4.11."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from escalon.api.app import app
from escalon.loop.storage import _conn, insert_loop_meta


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "calib.sqlite"
    monkeypatch.setenv("ESCALON_DB_PATH", str(db))
    return TestClient(app)


def _seed(loop_id: str, calib: list[dict] | None) -> None:
    insert_loop_meta(loop_id=loop_id, agent_spec_json="{}")
    if calib is not None:
        conn = _conn()
        try:
            conn.execute(
                "UPDATE loops SET calibration_set_json=? WHERE id=?",
                (json.dumps(calib), loop_id),
            )
        finally:
            conn.close()


def test_calibration_set_returns_persisted_items(client):
    _seed("loop-1", [
        {"input": "i1", "output": "o1", "scores": {"clarity": 4}},
        {"input": "i2", "output": "o2", "scores": {"clarity": 5}},
    ])
    res = client.get("/api/loops/loop-1/calibration-set")
    assert res.status_code == 200
    body = res.json()
    assert body["loop_id"] == "loop-1"
    assert len(body["items"]) == 2
    assert body["items"][0]["input"] == "i1"


def test_calibration_set_404_when_loop_missing(client):
    res = client.get("/api/loops/none/calibration-set")
    assert res.status_code == 404


def test_calibration_set_empty_when_unset(client):
    _seed("loop-2", calib=None)
    res = client.get("/api/loops/loop-2/calibration-set")
    assert res.status_code == 200
    assert res.json() == {"loop_id": "loop-2", "items": []}
```

> If the `loops.calibration_set_json` column does not yet exist, this test exposes that — fix by adding a migration in `storage.py`'s `_ensure_schema_migrations`. Master plan Phase 1 Tasks 1+2 should already have added it; verify before continuing.

- [ ] **Step 2: Confirm fail**

```bash
uv run pytest tests/api/test_calibration_set_endpoint.py -v
```

Expected: 3 fails (route undefined). If "no such column: calibration_set_json", stop and add the migration.

- [ ] **Step 3: Add the route**

Insert into `src/escalon/api/loops.py` directly after `/blocks`:

```python
@router.get("/{loop_id}/calibration-set")
async def get_calibration_set(loop_id: str) -> dict:
    """Return the calibration_set_json stored at loop creation. Used by the
    viewer's anchor inspector to map anchor indices → real items. Spec §4.11.
    """
    import json as _json

    conn = _conn()
    try:
        row = conn.execute(
            "SELECT calibration_set_json FROM loops WHERE id=?", (loop_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="loop not found")
        raw = row["calibration_set_json"] or "[]"
        items = _json.loads(raw) if raw else []
    finally:
        conn.close()
    return {"loop_id": loop_id, "items": items}
```

- [ ] **Step 4: Confirm pass**

```bash
uv run pytest tests/api/test_calibration_set_endpoint.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Frontend type + api method**

Edit `escalon-web/src/lib/types.ts` — add:

```typescript
export interface CalibrationItem {
  input: string;
  output: string;
  scores: Record<string, number>;
}
```

Edit the existing `NodeDetail` interface (find via `grep -n NodeDetail escalon-web/src/lib/types.ts`) — extend with:

```typescript
  eval_metadata?: {
    anchors_used?: number[];
    per_criterion_council?: Record<string, number>;
    per_criterion_rubric?: Record<string, number>;
    [key: string]: unknown;
  };
```

> If `NodeDetail` already exposes `eval_metadata` of an opaque type, leave it.

Edit `escalon-web/src/lib/api.ts` — add inside the `api` object:

```typescript
  getCalibrationSet(loopId: string) {
    return http<{ loop_id: string; items: CalibrationItem[] }>(
      "GET",
      `/api/loops/${loopId}/calibration-set`,
    );
  },
```

…and import `CalibrationItem` at the top with the other type imports.

- [ ] **Step 6: Component**

Create `escalon-web/src/components/viewer/CalibrationAnchorPopover.tsx`:

```typescript
// Shows the calibration items the council judge consumed when scoring this node.
// Triggered from NodeDetailPanel. Spec §4.11.

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../../lib/api";
import type { CalibrationItem } from "../../lib/types";

interface Props {
  loopId: string;
  anchorIndices: number[];
  onClose: () => void;
}

export function CalibrationAnchorPopover({ loopId, anchorIndices, onClose }: Props) {
  const [items, setItems] = useState<CalibrationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api.getCalibrationSet(loopId)
      .then((res) => {
        if (cancelled) return;
        setItems(res.items);
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [loopId]);

  const used = anchorIndices
    .map((i) => ({ idx: i, item: items[i] }))
    .filter((x) => x.item != null);

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="calib-popover-title"
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.55)",
        display: "flex", alignItems: "center", justifyContent: "center",
        zIndex: 110,
      }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div style={{
        background: "var(--color-bg-card)", border: "1px solid var(--color-border)",
        padding: "20px 24px", maxWidth: 640, maxHeight: "80vh", overflow: "auto",
      }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <h3 id="calib-popover-title" style={{ margin: 0, fontSize: 14 }}>
            calibration anchors used <span style={{ color: "var(--color-text-faint)", marginLeft: 6 }}>{used.length}/{anchorIndices.length}</span>
          </h3>
          <button onClick={onClose} aria-label="close">×</button>
        </div>

        {loading && <div style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>loading…</div>}
        {error && <div style={{ color: "var(--color-status-rejected)", fontFamily: "var(--font-mono)", fontSize: 11 }}>{error}</div>}

        {!loading && !error && used.length === 0 && (
          <div style={{ fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--color-text-faint)" }}>
            no anchors recorded
          </div>
        )}

        {used.map(({ idx, item }) => (
          <div key={idx} style={{ marginBottom: 12, padding: 10, border: "1px solid var(--color-border)" }}>
            <div style={{ fontSize: 10, color: "var(--color-text-faint)" }}>anchor #{idx}</div>
            <div style={{ marginTop: 4, fontFamily: "var(--font-mono)", fontSize: 11 }}>
              <div style={{ color: "var(--color-text-muted)" }}>INPUT</div>
              <div>{item.input}</div>
              <div style={{ color: "var(--color-text-muted)", marginTop: 6 }}>OUTPUT</div>
              <div>{item.output}</div>
              <div style={{ color: "var(--color-text-muted)", marginTop: 6 }}>SCORES</div>
              <div>{Object.entries(item.scores).map(([k, v]) => `${k}=${v}`).join(", ")}</div>
            </div>
          </div>
        ))}
      </div>
    </div>,
    document.body,
  );
}
```

- [ ] **Step 7: Trigger from NodeDetailPanel**

Edit `escalon-web/src/components/NodeDetailPanel.tsx`. Find the node detail body (likely renders score, strategy, target, rationale). Add a button row that opens the popover. Locate the existing rationale/score block — typical pattern:

```tsx
{node.rationale && (
  <div className="row"><span>rationale</span><span className="v">{node.rationale}</span></div>
)}
```

Right after, add (assuming `loopId` is already in scope or threaded as a prop):

```tsx
{node.eval_metadata?.anchors_used && node.eval_metadata.anchors_used.length > 0 && (
  <button
    className="btn-ghost"
    onClick={() => setShowAnchors(true)}
    style={{ marginTop: 8, fontSize: 11 }}
  >
    anchors used: {node.eval_metadata.anchors_used.length}
  </button>
)}
{showAnchors && node.eval_metadata?.anchors_used && (
  <CalibrationAnchorPopover
    loopId={loopId}
    anchorIndices={node.eval_metadata.anchors_used}
    onClose={() => setShowAnchors(false)}
  />
)}
```

Add at the top of the component:

```typescript
import { useState } from "react";
import { CalibrationAnchorPopover } from "./viewer/CalibrationAnchorPopover";
```

And inside the component body:

```typescript
  const [showAnchors, setShowAnchors] = useState(false);
```

> If `NodeDetailPanel` doesn't yet receive `loopId` as a prop, add it. Find the call site in `LoopViewer.tsx` (`<NodeDetailPanel ... />`) and pass `loopId={loopId}`.

- [ ] **Step 8: Build**

```bash
cd escalon-web && npm run build 2>&1 | tail -10
```

Expected: build passes.

- [ ] **Step 9: Vitest**

Create `escalon-web/src/components/viewer/CalibrationAnchorPopover.test.tsx`:

```typescript
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, waitFor } from "@testing-library/react";
import { CalibrationAnchorPopover } from "./CalibrationAnchorPopover";

const fetchMock = vi.fn();
beforeEach(() => { global.fetch = fetchMock as unknown as typeof fetch; });
afterEach(() => { vi.resetAllMocks(); });

describe("CalibrationAnchorPopover", () => {
  it("renders the items at the given indices", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true, text: async () => JSON.stringify({
        loop_id: "l1",
        items: [
          { input: "i0", output: "o0", scores: { clarity: 4 } },
          { input: "i1", output: "o1", scores: { clarity: 5 } },
          { input: "i2", output: "o2", scores: { clarity: 3 } },
        ],
      }),
    });
    const { container } = render(
      <CalibrationAnchorPopover loopId="l1" anchorIndices={[0, 2]} onClose={() => {}} />,
    );
    await waitFor(() => expect(container.textContent).toContain("i0"));
    expect(container.textContent).toContain("i2");
    expect(container.textContent).not.toContain("i1");
    expect(container.textContent).toContain("clarity=4");
  });
});
```

Run: `cd escalon-web && npx vitest run src/components/viewer/CalibrationAnchorPopover.test.tsx`

Expected: 1 passed.

- [ ] **Step 10: Commit**

```bash
git add tests/api/test_calibration_set_endpoint.py src/escalon/api/loops.py
git add escalon-web/src/lib/types.ts escalon-web/src/lib/api.ts
git add escalon-web/src/components/viewer/CalibrationAnchorPopover.tsx escalon-web/src/components/viewer/CalibrationAnchorPopover.test.tsx
git add escalon-web/src/components/NodeDetailPanel.tsx
git commit -m "feat(viewer): calibration anchor inspector on scored nodes"
```

---

## Phase 8 — End-to-end smoke

### Task 14: Manual smoke

**Files:** none

- [ ] **Step 1: Run backend + frontend**

```bash
# terminal A
cd /Users/jollenshoulddai/Desktop/escalon
uv run uvicorn escalon.api.app:app --reload --port 8000 2>&1 | tee /tmp/escalon-api.log
```

```bash
# terminal B
cd /Users/jollenshoulddai/Desktop/escalon/escalon-web
npm run dev
```

- [ ] **Step 2: Create a custom-described loop with the existing wizard or a curl call**

```bash
curl -s -X POST http://localhost:8000/api/loops \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "p11-smoke",
    "agent_archetype": "creative",
    "task_description": "dark humor",
    "source": {"kind": "describe", "description": "tell short dark jokes", "block_prompt": "joke writer"},
    "eval_source": {"kind": "manual", "rows": [{"input": "coffee"}, {"input": "deadlines"}]},
    "strategies": ["prompt_rewrite"],
    "budget": {"usd_cap": 0.5, "max_iters": 3, "parallel": 1}
  }'
```

Note the returned `loop_id`. Then:

```bash
curl -s -X POST http://localhost:8000/api/loops/<loop_id>/start
```

- [ ] **Step 3: Open the viewer and verify**

Navigate to `http://localhost:5173/loops/<loop_id>`. Verify:

- [ ] dynamic block chips reflect the spec (in this minimal smoke, the spec has one block — it should show that one id, not the legacy 5).
- [ ] events rail populates as the loop runs.
- [ ] "research notes" rail shows reflection rows (one per accepted/rejected variant).
- [ ] "rubric" rail shows v0 with the inferred criteria; if a `rubric_evolved` event fires, history dropdown appears.
- [ ] no errors in the browser console.

- [ ] **Step 4: Force a plateau modal (manual injection)**

To smoke-test the modal without waiting for a real plateau, inject a fake `rubric_evolution_pending` event via the existing event store. The simplest path: stop the loop, then run a one-shot script:

```python
# scripts/smoke_p11_plateau.py
import json, sqlite3, sys, uuid
from datetime import UTC, datetime

loop_id = sys.argv[1]
db_path = "escalon.sqlite"
conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
seq = conn.execute(
    "SELECT COALESCE(MAX(sequence_id), 0) + 1 FROM events WHERE loop_id=?", (loop_id,),
).fetchone()[0]
conn.execute(
    "INSERT INTO events(loop_id, sequence_id, ts, kind, data_json) VALUES (?, ?, ?, ?, ?)",
    (loop_id, seq, datetime.now(UTC).isoformat(), "rubric_evolution_pending",
     json.dumps({
         "proposed_rubric": {"criteria": [
             {"name": "humor", "description": "is it funny", "weight": 0.5},
             {"name": "darkness", "description": "no cruelty", "weight": 0.5},
         ]},
         "rationale": "plateau pressure 3 — radical proposal",
         "trigger": "plateau",
     })),
)
conn.commit()
print(f"injected pending event seq={seq} for loop_id={loop_id}")
```

Run: `uv run python scripts/smoke_p11_plateau.py <loop_id>`

Verify in the viewer:

- [ ] modal appears with three buttons.
- [ ] approve fires `POST /api/loops/<id>/rubric/approve` (visible in network tab) and modal closes.
- [ ] re-inject and click reject — modal closes, `loop_resumed` event with `reason: rubric_rejected` follows.
- [ ] re-inject and click edit — editor appears, modify a weight, click "save + resume" — verify a new entry appears in `/api/loops/<id>/rubric/versions` with `generated_from: "user_edit"`.

- [ ] **Step 5: Anchor popover smoke**

Click any scored node in the lineage tree. If the loop ran with the council evaluator (Phase 3), the node detail panel shows an "anchors used: N" button. Click it — verify the popover renders the calibration items.

If the test loop above didn't run with calibration anchors, that's expected (the demo seed had no `calibration_set` in the body). The unit test in Task 13 covers correctness.

- [ ] **Step 6: Final commit if any nits**

```bash
git status
# expect clean (all earlier tasks committed)
```

If `scripts/smoke_p11_plateau.py` was kept, commit it:

```bash
git add scripts/smoke_p11_plateau.py
git commit -m "chore(scripts): p11 plateau modal smoke injector"
```

---

## Where this plan ends, and what comes next

After this plan, the LoopViewer is feature-complete for the T1.1 demo:

- dynamic blocks (no hardcoded list)
- live reflection notes + slot for D2 discoveries
- live rubric with drift bars + version history with diff
- plateau modal with three real actions
- calibration anchor inspector on every scored cell

What lights up next when **Phase 9 (D2 discovery)** ships:

- `discovery_started`, `discovery_finding`, `discovery_completed`, `strategy_proposed` events fire from the engine.
- The "discoveries" sub-section of `ResearchNotesRail` populates with query groups + finding cards + authority bars.
- The "proposals" sub-section populates with auto-injected and pending strategies.
- No further frontend work required — wiring is already in place.

Other deferred items that touch this rail:
- Per-finding accept/reject buttons for `strategy_proposed{status: pending}` — needs P9 to ship the `POST /api/loops/{id}/proposals/{pid}/approve` endpoint. The rail can render the button; it currently no-ops if clicked.
- Streaming live council histogram on each cell (DoD §6) — requires Phase 3 emit format alignment; out of P11 scope.
- Real pause/resume buttons stop being theatre — already shipped (commit 671d92b).

---

## Self-Review

**Spec coverage for this plan's scope:**

| Spec section | Tasks covering it |
|---|---|
| §4.11 dynamic block list | Task 1 (backend), Task 7 (frontend) |
| §4.11 research notes rail (reflection + discovery + proposals) | Task 4 (event kinds), Task 8 (rail) |
| §4.11 rubric rail (current + drift + version history) | Task 2 (backend), Task 9 (diff), Task 10 (hook), Task 11 (rail) |
| §4.11 plateau modal (approve/reject/edit) | Task 3 (edit endpoint), Task 12 (modal) |
| §4.11 calibration anchor inspector | Task 13 (endpoint + popover + NodeDetailPanel) |
| §4.12 GET /blocks, GET /rubric/versions, POST /rubric/edit | Tasks 1, 2, 3 |
| §10 DoD T1.1 viewer requirements | Cumulative across all tasks |
| §4.10 ReflectionNote / DiscoveryFinding / StrategyProposal payload schemas | Task 5 (types only — actual emission is P9) |

**Placeholder scan:** searched plan for "TBD", "TODO", "implement later", "fill in", "similar to". Result: zero matches in task bodies. The only forward references are explicit out-of-scope markers ("when P9 ships", "Phase 9 will emit X").

**Type consistency:** `LoopBlock`, `RubricCriterion`, `RubricVersion`, `ReflectionNotePayload`, `DiscoveryFindingPayload`, `StrategyProposalPayload`, `RubricPendingPayload`, `RubricEvolvedPayload`, `CalibrationItem` introduced in Task 5 — referenced consistently in Tasks 7, 8, 9, 10, 11, 12, 13. `EventKind` extended in Task 5 covers the four discovery kinds added in Task 4. `api.getBlocks/getRubricVersions/approveRubric/rejectRubric/editRubric/getCalibrationSet` introduced in Task 6 + Task 13 — used in Tasks 7, 10, 12, 13.

**Bite-sized check:** every task has 4–10 numbered steps. Each code-step contains the actual code; each command-step shows the exact command + expected output. Every test step is paired with a confirm-fail and a confirm-pass.

**Backend dependency check:** the backend endpoints (Tasks 1-3, 13) require:
- `loops.calibration_set_json` column — assumed shipped by master plan Phase 1.
- `agent_spec_json` — assumed shipped.
- `rubric_versions` table + `insert_rubric_version` + `load_rubric_versions` — already in master.
- `pause_registry.resume`, `set_pending_directive`, `set_loop_paused`, `pop_pending_directive` — already in master.
- `rubric_evolution_pending` event already emitted by Phase 8 engine. If Phase 8 hasn't shipped the radical-proposal path yet, the modal simply never triggers — no error.

**Frontend dependency check:**
- `Pill` from `primitives.tsx` with at least `variant: "muted" | "accent" | "warn" | "mint"` — verify before starting Phase 4.
- `useMutation`/`useQueryClient` from `@tanstack/react-query` — verify with `grep -rn "@tanstack/react-query" escalon-web/package.json escalon-web/src/`. If missing, replace with manual async handlers (noted inline in Task 12).
- `vitest` + `@testing-library/react` + `jsdom` — install if missing (noted inline in Task 7).

If any of the above is not in place, fix before starting the dependent task; do not skip the test step.

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-03-phase-11-frontend-rails.md`. Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks, fast iteration.

**2. Inline Execution** — Execute tasks in this session using superpowers:executing-plans, batch execution with checkpoints.

Which approach?
