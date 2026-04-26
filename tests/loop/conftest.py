"""Shared loop test fixtures."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from escalon.loop.storage import init_schema


@pytest.fixture
def tmp_db(tmp_path: Path):
    """Create a temporary SQLite database with schema initialized."""
    conn = sqlite3.connect(str(tmp_path / "test.db"), isolation_level=None)
    conn.row_factory = sqlite3.Row
    init_schema(conn)
    yield conn
    conn.close()
