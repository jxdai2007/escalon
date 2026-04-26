"""Sandboxed code execution for HumanEval-style test runs.

Runs a candidate solution + HF test suite via subprocess with a hard timeout. Returns
(passed, error_summary). Used by Agent 2 rubric (correctness = pass@1) and by the
tester block itself.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ExecResult:
    passed: bool
    error: str                # empty on pass; traceback tail on fail
    timed_out: bool = False
    stdout_tail: str = ""


def run_humaneval(
    prompt: str,
    candidate_code: str,
    test_suite: str,
    entry_point: str,
    *,
    timeout_s: float = 10.0,
) -> ExecResult:
    """Run `candidate_code` against HumanEval's `test_suite` in an isolated subprocess.

    HumanEval schema:
        prompt: function signature + docstring (e.g. "def sum_list(l):\\n    '...'")
        candidate_code: the body the agent wrote (may or may not include the signature)
        test_suite: module that defines `def check(candidate): ...` with assertions
        entry_point: function name to pass into check()

    Returns ExecResult(passed=True) iff subprocess exits 0.
    """
    # Normalize candidate: if the agent returned just a body (indented), prefix the prompt's
    # signature. If the agent re-included the signature, use as-is.
    full_fn = _assemble_solution(prompt, candidate_code, entry_point)

    runner = f"""{full_fn}

{test_suite}

check({entry_point})
print("__OK__")
"""
    tmp = Path(tempfile.mkdtemp(prefix="escalon_humaneval_"))
    try:
        script = tmp / "runner.py"
        script.write_text(runner)
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(script)],
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            return ExecResult(False, f"timeout after {timeout_s}s", timed_out=True)

        out = (proc.stdout or "")
        err = (proc.stderr or "")
        passed = proc.returncode == 0 and "__OK__" in out
        return ExecResult(
            passed=passed,
            error="" if passed else _tail(err, 400) or _tail(out, 400) or f"exit={proc.returncode}",
            stdout_tail=_tail(out, 200),
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _tail(s: str, n: int) -> str:
    s = s.strip()
    return s[-n:] if len(s) > n else s


def _assemble_solution(prompt: str, candidate: str, entry_point: str) -> str:
    """Decide whether `candidate` already includes the signature.

    Heuristic: if the candidate contains `def {entry_point}(` it's a full function; use
    as-is. Else assume it's the body and prepend the prompt.
    """
    if f"def {entry_point}(" in candidate:
        return candidate.strip() + "\n"
    # Strip trailing whitespace from prompt so body aligns.
    return prompt.rstrip() + "\n" + candidate.rstrip() + "\n"
