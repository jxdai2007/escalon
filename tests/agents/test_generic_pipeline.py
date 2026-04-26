"""Tests for run_generic_pipeline and spec_from_dict."""
import asyncio
import dataclasses
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from escalon.agents.base import AgentSpec, Block
from escalon.agents.generic_solo import (
    GENERIC_PIPELINE_AGENT_ID,
    run_generic_pipeline,
    spec_from_dict,
)


def make_spec(n_blocks: int) -> AgentSpec:
    return AgentSpec(
        agent_id=GENERIC_PIPELINE_AGENT_ID,
        archetype="solo",
        task_description="test task",
        blocks=[
            Block(
                id=f"b{i}",
                name=f"block{i}",
                prompt=f"prompt {i}",
                model="openrouter/anthropic/claude-haiku-4-5",
                max_tokens=32,
                temperature=0.5,
            )
            for i in range(n_blocks)
        ],
    )


@pytest.mark.asyncio
async def test_pipeline_two_blocks_threads_output():
    spec = make_spec(2)
    row = {"input": "hello world"}
    outputs = ["first_block_out", "second_block_out"]
    call_num = 0

    async def fake_execute(block, content, *, client, task_description):
        nonlocal call_num
        result = MagicMock()
        result.output = outputs[call_num]
        call_num += 1
        return result

    with patch("escalon.agents.generic_solo.execute_block", side_effect=fake_execute):
        trace = await run_generic_pipeline(spec, row)

    assert trace.final_output == "second_block_out"
    assert len(trace.steps) == 2
    # block 1 received block 0's output as its content
    assert "first_block_out" in trace.steps[1].input_summary


@pytest.mark.asyncio
async def test_pipeline_single_block():
    spec = make_spec(1)
    row = {"input": "single input"}

    async def fake_execute(block, content, *, client, task_description):
        result = MagicMock()
        result.output = "done"
        return result

    with patch("escalon.agents.generic_solo.execute_block", side_effect=fake_execute):
        trace = await run_generic_pipeline(spec, row)

    assert trace.final_output == "done"
    assert len(trace.steps) == 1


def test_spec_from_dict_round_trip():
    original = make_spec(2)
    d = dataclasses.asdict(original)
    reconstructed = spec_from_dict(d)
    assert len(reconstructed.blocks) == 2
    assert reconstructed.task_description == "test task"
    assert reconstructed.blocks[0].id == "b0"


def test_spec_from_dict_single_block():
    d = {
        "task_description": "write captions",
        "blocks": [
            {
                "id": "block0",
                "name": "captioner",
                "prompt": "You are funny.",
                "model": "openrouter/anthropic/claude-haiku-4-5",
                "max_tokens": 80,
                "temperature": 0.9,
            }
        ],
    }
    spec = spec_from_dict(d)
    assert len(spec.blocks) == 1
    assert spec.blocks[0].name == "captioner"
