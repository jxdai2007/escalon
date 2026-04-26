"""Render an executable Python agent.py from an AgentSpec dict."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Template

_TEMPLATE_PATH = Path(__file__).parent / "template.py.j2"
_RUNTIME_PATH = Path(__file__).parent / "runtime.py"


def render_python_export(
    *,
    spec: dict,
    loop_id: str,
    score: float,
    baseline_score: float,
    filename: str | None = None,
) -> str:
    """Render the spec into a self-contained Python file string.

    The runtime.py source is embedded verbatim (minus its module docstring header)
    so the generated file is fully self-contained — no `escalon` import.
    """
    tmpl = Template(_TEMPLATE_PATH.read_text())
    runtime_source = _strip_module_docstring(_RUNTIME_PATH.read_text())
    strategies = sorted({
        k for b in spec.get("blocks", [])
        for k in (b.get("meta") or {})
        if k in {"self_consistency_n", "self_refine_max_iters", "is_critic", "is_summarizer"}
    })
    return tmpl.render(
        agent_id=spec.get("agent_id", "agent"),
        task_description=spec.get("task_description", ""),
        loop_id=loop_id,
        score=score,
        baseline_score=baseline_score,
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        blocks=spec.get("blocks", []),
        strategies=strategies,
        tools=spec.get("tools", []),
        spec_json=json.dumps(spec, indent=2),
        runtime_source=runtime_source,
        filename=filename or f"{spec.get('agent_id', 'agent')}.py",
    )


def _strip_module_docstring(source: str) -> str:
    """Remove the leading triple-quoted docstring and any `from __future__` imports.

    Avoids two module docstrings in the generated file (one from the template,
    one from runtime.py) and avoids `from __future__` appearing after other code
    (Python requires __future__ imports at the top of the file).
    """
    lines = source.splitlines()
    if not lines:
        return source
    start = 0
    # Strip leading docstring if present
    if lines[0].lstrip().startswith('"""'):
        end = None
        for i, line in enumerate(lines):
            if i == 0:
                if line.count('"""') >= 2:
                    end = 0
                    break
                continue
            if '"""' in line:
                end = i
                break
        if end is not None:
            start = end + 1
    # Skip blank lines and `from __future__` imports after the docstring
    while start < len(lines):
        stripped = lines[start].strip()
        if stripped == "" or stripped.startswith("from __future__"):
            start += 1
        else:
            break
    return "\n".join(lines[start:])
