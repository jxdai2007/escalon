"""End-to-end smoke: spawn the installed `escalon` binary as a subprocess.

The CLI defaults to mock pipeline (no LLM API calls), so these run in CI
without API keys. The real-LLM smoke is opt-in via env var.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_escalon(*args, timeout=120, env_extra=None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    # Belt-and-suspenders: explicitly request mock pipeline.
    env["ESCALON_USE_MOCK_PIPELINE"] = "1"
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-m", "escalon.cli", *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def test_help_subprocess():
    result = _run_escalon("--help")
    assert result.returncode == 0, f"stderr: {result.stderr}"
    for verb in ("run", "bench", "matrix", "export", "serve"):
        assert verb in result.stdout, f"missing verb {verb!r} in --help"


def test_version_subprocess():
    result = _run_escalon("--version")
    assert result.returncode == 0
    assert "escalon" in result.stdout.lower()


def test_run_humor_completes_with_mock_pipeline():
    """Full `escalon run` end-to-end with mock evaluator/diagnose/picker/applier.

    No API keys required. Verifies all 6 stage markers emit and CLI exits 0.
    """
    result = _run_escalon("run", "humor", "humor_nyer", "--n", "2", timeout=60)
    assert result.returncode == 0, (
        f"exit {result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    for stage in ("INTROSPECT", "BASELINE", "DIAGNOSE", "SELECT", "EXECUTE", "WINNER"):
        assert f"[{stage}]" in result.stdout, (
            f"missing [{stage}] marker. Output:\n{result.stdout}"
        )


def test_matrix_v1_deferral_message():
    """Matrix subcommand cleanly defers to v1.0 with exit 2 + helpful message."""
    result = _run_escalon("matrix", "humor,coder", "humor_nyer,humaneval")
    assert result.returncode == 2
    assert "v1.0" in result.stdout.lower() or "v1.0" in result.stderr.lower()


def test_export_v1_deferral_message():
    """Export subcommand cleanly defers to v1.0 with exit 2 + helpful message."""
    result = _run_escalon("export", "r_test123")
    assert result.returncode == 2
    assert "v1.0" in result.stdout.lower() or "v1.0" in result.stderr.lower()


@pytest.mark.skipif(
    not os.environ.get("ESCALON_RUN_REAL_SMOKE"),
    reason="Real-LLM smoke gated; set ESCALON_RUN_REAL_SMOKE=1 to run.",
)
def test_run_humor_real_llm_smoke():
    """Opt-in real-LLM smoke. Requires API keys in env."""
    env_extra = {"ESCALON_USE_MOCK_PIPELINE": "0"}
    result = _run_escalon(
        "run", "humor", "humor_nyer", "--n", "2",
        timeout=300, env_extra=env_extra,
    )
    assert result.returncode == 0, f"stderr: {result.stderr}"
    for stage in ("INTROSPECT", "BASELINE", "DIAGNOSE", "SELECT", "EXECUTE", "WINNER"):
        assert f"[{stage}]" in result.stdout
