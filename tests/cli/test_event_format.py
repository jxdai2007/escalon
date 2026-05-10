"""Unit tests for stage-line formatter."""

from __future__ import annotations

import io
import re

from escalon.cli_format import emit, format_stage

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def test_format_stage_no_tty_strips_ansi():
    line = format_stage("INTROSPECT", "archetype=solo", tty=False)
    assert line == "[INTROSPECT] archetype=solo"
    assert _ANSI_RE.search(line) is None


def test_format_stage_tty_includes_ansi():
    line = format_stage("WINNER", "prompt-rewrite", tty=True)
    assert "[WINNER]" in line
    # Must include at least one ANSI escape when tty=True.
    assert _ANSI_RE.search(line) is not None


def test_format_stage_unknown_stage_no_color_no_crash():
    line = format_stage("CUSTOM_STAGE", "hello", tty=True)
    assert "[CUSTOM_STAGE]" in line
    assert "hello" in line


def test_emit_writes_to_provided_stream():
    buf = io.StringIO()
    emit("BASELINE", "n=5 mu=0.55", stream=buf)
    output = buf.getvalue()
    # StringIO.isatty() returns False -> no ANSI.
    assert output.strip() == "[BASELINE] n=5 mu=0.55"


def test_emit_each_call_one_line():
    buf = io.StringIO()
    emit("INTROSPECT", "a", stream=buf)
    emit("BASELINE", "b", stream=buf)
    lines = buf.getvalue().strip().splitlines()
    assert len(lines) == 2
    assert lines[0] == "[INTROSPECT] a"
    assert lines[1] == "[BASELINE] b"
