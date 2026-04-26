"""Task 1 — TraceStep must carry reasoning_tokens and latency_ms."""

from escalon.agents.base import TraceStep


def test_trace_step_has_reasoning_tokens_default_zero():
    step = TraceStep(
        block_id="b1", block_name="draft", input_summary="hi", output="out"
    )
    assert step.reasoning_tokens == 0


def test_trace_step_has_latency_ms_default_zero():
    step = TraceStep(
        block_id="b1", block_name="draft", input_summary="hi", output="out"
    )
    assert step.latency_ms == 0


def test_trace_step_accepts_nonzero_values():
    step = TraceStep(
        block_id="b1",
        block_name="draft",
        input_summary="hi",
        output="out",
        reasoning_tokens=42,
        latency_ms=123,
    )
    assert step.reasoning_tokens == 42
    assert step.latency_ms == 123
