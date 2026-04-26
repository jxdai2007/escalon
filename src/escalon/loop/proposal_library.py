"""Per-loop proposal library — composed strategies discovered by the agentic selector.

Persisted in the proposal_library SQLite table (see storage.py). Scope is per-loop_id;
records do not bleed across loops.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass


@dataclass
class ProposalRecord:
    """One composed-strategy proposal stored for a loop."""
    name: str
    description: str
    plan: list[dict]
    source_urls: list[str]
    rationale: str
    pick_count: int
    win_count: int


class ProposalLibrary:
    """CRUD for per-loop composed strategies. All ops scoped by loop_id."""

    def __init__(self, *, conn: sqlite3.Connection, loop_id: str) -> None:
        self._conn = conn
        self._loop_id = loop_id

    def register(
        self,
        *,
        name: str,
        description: str,
        plan: list[dict],
        source_urls: list[str],
        rationale: str,
    ) -> None:
        """Insert if absent. Idempotent: existing record is NOT overwritten."""
        self._conn.execute(
            """
            INSERT OR IGNORE INTO proposal_library
              (loop_id, name, description, plan_json, source_urls_json, rationale)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                self._loop_id, name, description,
                json.dumps(plan), json.dumps(source_urls), rationale,
            ),
        )

    def list(self) -> list[ProposalRecord]:
        """Return all proposals for this loop, in insertion order."""
        rows = self._conn.execute(
            """
            SELECT name, description, plan_json, source_urls_json, rationale,
                   pick_count, win_count
            FROM proposal_library
            WHERE loop_id = ?
            ORDER BY created_at ASC
            """,
            (self._loop_id,),
        ).fetchall()
        return [
            ProposalRecord(
                name=r["name"],
                description=r["description"] or "",
                plan=json.loads(r["plan_json"]),
                source_urls=json.loads(r["source_urls_json"] or "[]"),
                rationale=r["rationale"] or "",
                pick_count=r["pick_count"],
                win_count=r["win_count"],
            )
            for r in rows
        ]

    def bump_pick(self, name: str) -> None:
        cur = self._conn.execute(
            "UPDATE proposal_library SET pick_count = pick_count + 1 "
            "WHERE loop_id = ? AND name = ?",
            (self._loop_id, name),
        )
        if cur.rowcount == 0:
            raise KeyError(f"proposal {name!r} not in library for loop {self._loop_id!r}")

    def bump_win(self, name: str) -> None:
        cur = self._conn.execute(
            "UPDATE proposal_library SET win_count = win_count + 1 "
            "WHERE loop_id = ? AND name = ?",
            (self._loop_id, name),
        )
        if cur.rowcount == 0:
            raise KeyError(f"proposal {name!r} not in library for loop {self._loop_id!r}")
