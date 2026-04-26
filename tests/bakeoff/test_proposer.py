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
    assert tasks[0].rubric is not None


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
    assert tasks == []
