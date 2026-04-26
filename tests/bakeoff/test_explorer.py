import pytest
from pathlib import Path
from unittest.mock import AsyncMock
from escalon.bakeoff.explorer import (
    heuristic_shortlist,
    pick_files_via_llm,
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
    assert "README.md" not in paths
    assert "foo.js" not in paths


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
    assert "huge.py" not in names
    assert "tiny.py" not in names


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
