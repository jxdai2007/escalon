from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from escalon.bakeoff.config import Bakeoff, BakeoffTask, BakeoffResult
from escalon.api.models import Rubric


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS bakeoffs (
    id TEXT PRIMARY KEY,
    repo_url TEXT,
    repo_path TEXT,
    models TEXT NOT NULL,
    evaluator TEXT NOT NULL,
    status TEXT NOT NULL,
    progress TEXT NOT NULL DEFAULT '{}',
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
    rubric TEXT NOT NULL,
    source_files TEXT NOT NULL,
    accepted INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS bakeoff_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bakeoff_id TEXT NOT NULL REFERENCES bakeoffs(id),
    task_id TEXT NOT NULL REFERENCES bakeoff_tasks(id),
    model TEXT NOT NULL,
    score REAL NOT NULL,
    per_criterion TEXT NOT NULL,
    cost_usd REAL NOT NULL,
    latency_ms INTEGER NOT NULL,
    output TEXT NOT NULL,
    eval_metadata TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    reasoning_tokens INTEGER NOT NULL DEFAULT 0,
    model_cost_usd REAL NOT NULL DEFAULT 0.0,
    cap_hit_pct REAL NOT NULL DEFAULT 0.0,
    score_per_1k_tok REAL NOT NULL DEFAULT 0.0
);

CREATE INDEX IF NOT EXISTS idx_bakeoff_results_lookup
    ON bakeoff_results(bakeoff_id, task_id, model);
"""


class BakeoffStorage:
    def __init__(self, db_path):
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    def init_schema(self) -> None:
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()
        # Idempotent migrations for pre-existing DBs
        _add_cols = [
            ("bakeoff_results", "tokens_in INTEGER NOT NULL DEFAULT 0"),
            ("bakeoff_results", "tokens_out INTEGER NOT NULL DEFAULT 0"),
            ("bakeoff_results", "reasoning_tokens INTEGER NOT NULL DEFAULT 0"),
            ("bakeoff_results", "model_cost_usd REAL NOT NULL DEFAULT 0.0"),
            ("bakeoff_results", "cap_hit_pct REAL NOT NULL DEFAULT 0.0"),
            ("bakeoff_results", "score_per_1k_tok REAL NOT NULL DEFAULT 0.0"),
        ]
        for table, coldef in _add_cols:
            try:
                self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {coldef}")  # noqa: S608
                self._conn.commit()
            except sqlite3.OperationalError:
                pass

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

    def get_bakeoff(self, id: str):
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

    def list_bakeoffs(self, *, limit: int = 50, offset: int = 0):
        rows = self._conn.execute(
            "SELECT id FROM bakeoffs ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [self.get_bakeoff(r["id"]) for r in rows]

    def update_bakeoff_status(self, id: str, *, status: str, progress: dict | None = None,
                               error: str | None = None, completed_at: datetime | None = None) -> None:
        params = [status]
        clauses = ["status = ?"]
        if progress is not None:
            clauses.append("progress = ?"); params.append(json.dumps(progress))
        if error is not None:
            clauses.append("error = ?"); params.append(error)
        if completed_at is not None:
            clauses.append("completed_at = ?"); params.append(completed_at.isoformat())
        params.append(id)
        self._conn.execute(f"UPDATE bakeoffs SET {', '.join(clauses)} WHERE id = ?", params)
        self._conn.commit()

    def insert_tasks(self, bakeoff_id: str, tasks: list) -> None:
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

    def list_tasks(self, bakeoff_id: str):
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

    def update_task(self, task_id: str, *, accepted=None, ideal_output=None, ideal_output_source=None) -> None:
        clauses = []
        params = []
        if accepted is not None:
            clauses.append("accepted = ?"); params.append(1 if accepted else 0)
        if ideal_output is not None:
            clauses.append("ideal_output = ?"); params.append(ideal_output)
        if ideal_output_source is not None:
            clauses.append("ideal_output_source = ?"); params.append(ideal_output_source)
        if not clauses:
            return
        params.append(task_id)
        self._conn.execute(f"UPDATE bakeoff_tasks SET {', '.join(clauses)} WHERE id = ?", params)
        self._conn.commit()

    def insert_result(self, r: BakeoffResult) -> None:
        self._conn.execute(
            "INSERT INTO bakeoff_results "
            "(bakeoff_id, task_id, model, score, per_criterion, cost_usd, latency_ms, output, eval_metadata, completed_at, "
            "tokens_in, tokens_out, reasoning_tokens, model_cost_usd, cap_hit_pct, score_per_1k_tok) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                r.bakeoff_id, r.task_id, r.model,
                r.score,
                json.dumps(r.per_criterion),
                r.cost_usd, r.latency_ms,
                r.output[:8192],
                json.dumps(r.eval_metadata),
                (r.completed_at or datetime.now(timezone.utc)).isoformat(),
                r.tokens_in, r.tokens_out, r.reasoning_tokens,
                r.model_cost_usd, r.cap_hit_pct, r.score_per_1k_tok,
            ),
        )
        self._conn.commit()

    def _row_to_result(self, r) -> BakeoffResult:
        return BakeoffResult(
            bakeoff_id=r["bakeoff_id"], task_id=r["task_id"], model=r["model"],
            score=r["score"], per_criterion=json.loads(r["per_criterion"]),
            cost_usd=r["cost_usd"], latency_ms=r["latency_ms"],
            output=r["output"], eval_metadata=json.loads(r["eval_metadata"]),
            completed_at=datetime.fromisoformat(r["completed_at"]),
            tokens_in=r["tokens_in"] if "tokens_in" in r.keys() else 0,
            tokens_out=r["tokens_out"] if "tokens_out" in r.keys() else 0,
            reasoning_tokens=r["reasoning_tokens"] if "reasoning_tokens" in r.keys() else 0,
            model_cost_usd=r["model_cost_usd"] if "model_cost_usd" in r.keys() else 0.0,
            cap_hit_pct=r["cap_hit_pct"] if "cap_hit_pct" in r.keys() else 0.0,
            score_per_1k_tok=r["score_per_1k_tok"] if "score_per_1k_tok" in r.keys() else 0.0,
        )

    def get_matrix(self, bakeoff_id: str):
        rows = self._conn.execute(
            "SELECT * FROM bakeoff_results WHERE bakeoff_id = ?",
            (bakeoff_id,),
        ).fetchall()
        return [self._row_to_result(r) for r in rows]

    def get_cell(self, bakeoff_id: str, task_id: str, model: str):
        row = self._conn.execute(
            "SELECT * FROM bakeoff_results WHERE bakeoff_id = ? AND task_id = ? AND model = ? "
            "ORDER BY completed_at DESC LIMIT 1",
            (bakeoff_id, task_id, model),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_result(row)
