"""Render an executable Python agent.py from an AgentSpec dict.

Also builds the downloadable handoff zip (`build_export_zip`) containing
README + spec + lineage + judge votes + rubric + invoke.py script.
"""
from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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


# === Handoff zip ==============================================================


def _winner_node(nodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Highest-score accepted node, or None if no accepted nodes."""
    accepted = [n for n in nodes if n.get("accepted")]
    if not accepted:
        return None
    return max(accepted, key=lambda n: n.get("score") or 0.0)


def _baseline_node(nodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Layer-0 root node (parent_id is None and strategy is None)."""
    roots = [n for n in nodes if n.get("parent_id") is None and not n.get("strategy")]
    if not roots:
        return None
    # Earliest by ts
    return min(roots, key=lambda n: n.get("ts") or "")


def _lineage_summary(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip lineage nodes to a portable handoff shape."""
    out = []
    for n in nodes:
        out.append({
            "id": n.get("id"),
            "parent_id": n.get("parent_id"),
            "layer": n.get("layer"),
            "score": n.get("score"),
            "delta_from_parent": n.get("delta_from_parent"),
            "strategy": n.get("strategy"),
            "target": n.get("target"),
            "rationale": n.get("rationale"),
            "accepted": bool(n.get("accepted")),
            "failure_reason": n.get("failure_reason"),
        })
    return out


def _winning_variant_prompts(spec: dict, winner: dict | None) -> dict[str, str]:
    """Return {block_id: prompt} for the winning spec's blocks.

    The agent_spec_json column already holds the winner-applied spec, so we
    pull prompts directly from it. winner.version_json may also carry block-
    level overrides on older schemas — merge those if present.
    """
    out: dict[str, str] = {}
    for b in spec.get("blocks", []) or []:
        bid = b.get("id") or b.get("name") or "block"
        out[str(bid)] = b.get("prompt", "")
    if winner and winner.get("version_json"):
        try:
            v = json.loads(winner["version_json"])
            if isinstance(v, dict):
                blocks = v.get("blocks") or []
                if isinstance(blocks, list):
                    for b in blocks:
                        if isinstance(b, dict) and "prompt" in b:
                            bid = b.get("id") or b.get("name") or "block"
                            out[str(bid)] = b.get("prompt", "")
        except (json.JSONDecodeError, TypeError):
            pass
    return out


def _archetype_blurb(spec: dict) -> str:
    """One-line description tailored to the agent archetype, if known."""
    a = (spec.get("archetype") or "").lower()
    if a == "solo":
        return "single-block llm agent. one prompt, one model, one output."
    if a == "team":
        return "multi-block agent (drafter → critic → reviser style)."
    if a == "tool":
        return "tool-using agent. wire tool stubs in invoke.py to your data."
    if a == "router":
        return "router agent. dispatches inputs across sub-blocks."
    return "llm agent built by escalon."


def _render_readme(
    *, spec: dict, loop_id: str, score: float, baseline_score: float,
    winner: dict | None, blocks_count: int,
) -> str:
    agent_id = spec.get("agent_id", "agent")
    archetype = spec.get("archetype", "unknown")
    task = spec.get("task_description", "(no task description)")
    primary_model = ""
    blocks = spec.get("blocks", []) or []
    if blocks:
        primary_model = blocks[0].get("model", "")
    delta = score - baseline_score
    win_rationale = (winner or {}).get("rationale") or "(no rationale recorded)"
    win_strategy = (winner or {}).get("strategy") or "baseline"
    return (
        f"# escalon export · {agent_id}\n"
        f"\n"
        f"loop: `{loop_id}` · generated: {datetime.now(UTC).isoformat(timespec='seconds')}\n"
        f"\n"
        f"## what this is\n"
        f"\n"
        f"{_archetype_blurb(spec)}  archetype `{archetype}`. "
        f"final score `{score:.3f}` (baseline `{baseline_score:.3f}`, "
        f"delta `{delta:+.3f}`).\n"
        f"\n"
        f"task: {task}\n"
        f"\n"
        f"## agent spec\n"
        f"\n"
        f"- agent_id: `{agent_id}`\n"
        f"- archetype: `{archetype}`\n"
        f"- blocks: {blocks_count}\n"
        f"- primary model: `{primary_model}`\n"
        f"- spec file: `agent_spec.json`\n"
        f"\n"
        f"the spec is a json blob with `blocks[]` (prompt, model, max_tokens, "
        f"temperature, meta). each block runs in order; output of block N is `{{input}}` for block N+1.\n"
        f"\n"
        f"## how to invoke\n"
        f"\n"
        f"```bash\n"
        f"pip install anthropic openai httpx\n"
        f"export ANTHROPIC_API_KEY=...   # or OPENAI_API_KEY / OPENROUTER_API_KEY\n"
        f"python invoke.py \"your input here\"\n"
        f"```\n"
        f"\n"
        f"`invoke.py` is self-contained — it embeds the spec and runtime. "
        f"to plug into a receiving llm workflow, either:\n"
        f"\n"
        f"1. shell out: `python invoke.py --json \"$INPUT\"` and parse the json `{{output, trace}}`.\n"
        f"2. import: `from invoke import SPEC, run; out, trace = await run(SPEC, input_text)`.\n"
        f"3. reconstruct: load `agent_spec.json` and call your own block executor — each block is a "
        f"chat-completion call with `{{input}}` token-substituted into `prompt`.\n"
        f"\n"
        f"## files in this archive\n"
        f"\n"
        f"- `README.md` — this file\n"
        f"- `agent_spec.json` — final winning AgentSpec (blocks, models, prompts, meta)\n"
        f"- `winning_prompts.json` — `{{block_id: prompt}}` for the winning variant, lifted out for easy diff\n"
        f"- `lineage.json` — full node tree with strategy + score per node\n"
        f"- `judge_votes.json` — per-criterion scores for the winning node\n"
        f"- `rubric.json` — final rubric used to evaluate variants\n"
        f"- `calibration.json` — calibration anchors (golden inputs/outputs the rubric was tuned against)\n"
        f"- `invoke.py` — runnable python script demonstrating one invocation\n"
        f"\n"
        f"## winning variant rationale\n"
        f"\n"
        f"strategy: `{win_strategy}`\n"
        f"\n"
        f"{win_rationale}\n"
    )


def build_export_zip(*, conn: sqlite3.Connection, loop_id: str) -> bytes:
    """Build a self-contained handoff zip for `loop_id`.

    Caller is responsible for the connection lifecycle and for raising 404 if
    the loop is missing — we fail loudly with KeyError otherwise.
    """
    from ..loop.storage import (
        get_current_rubric_version_id,
        load_lineage_nodes,
        load_rubric_versions,
    )

    loop_row = conn.execute(
        "SELECT agent_spec_json, rubric_json, calibration_set_json "
        "FROM loops WHERE id=?", (loop_id,),
    ).fetchone()
    if loop_row is None:
        raise KeyError(f"loop {loop_id} not found")
    if not loop_row["agent_spec_json"]:
        raise KeyError(f"loop {loop_id} has no agent_spec yet")

    spec = json.loads(loop_row["agent_spec_json"])
    nodes = load_lineage_nodes(conn, loop_id=loop_id)
    winner = _winner_node(nodes)
    baseline = _baseline_node(nodes)
    score = float(winner["score"]) if winner else 0.0
    baseline_score = float(baseline["score"]) if baseline else score

    # Rubric: prefer rubric_versions table (latest), fall back to loops.rubric_json
    rubric_obj: Any = {}
    versions = load_rubric_versions(conn, loop_id=loop_id)
    if versions:
        latest_id = get_current_rubric_version_id(conn, loop_id=loop_id)
        latest = next((v for v in versions if v["id"] == latest_id), versions[-1])
        try:
            rubric_obj = {
                "id": latest["id"],
                "criteria": json.loads(latest["criteria_json"]),
                "generated_from": latest.get("generated_from"),
                "layer_introduced": latest.get("layer_introduced"),
            }
        except (json.JSONDecodeError, TypeError):
            rubric_obj = {}
    elif loop_row["rubric_json"]:
        try:
            rubric_obj = json.loads(loop_row["rubric_json"])
        except (json.JSONDecodeError, TypeError):
            rubric_obj = {}

    judge_votes: Any = {}
    if winner and winner.get("per_criterion_json"):
        try:
            judge_votes = json.loads(winner["per_criterion_json"])
        except (json.JSONDecodeError, TypeError):
            judge_votes = {}

    calibration: Any = []
    if loop_row["calibration_set_json"]:
        try:
            calibration = json.loads(loop_row["calibration_set_json"])
        except (json.JSONDecodeError, TypeError):
            calibration = []

    invoke_py = render_python_export(
        spec=spec, loop_id=loop_id, score=score, baseline_score=baseline_score,
        filename="invoke.py",
    )
    readme = _render_readme(
        spec=spec, loop_id=loop_id, score=score, baseline_score=baseline_score,
        winner=winner, blocks_count=len(spec.get("blocks", []) or []),
    )
    winning_prompts = _winning_variant_prompts(spec, winner)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.md", readme)
        zf.writestr("agent_spec.json", json.dumps(spec, indent=2))
        zf.writestr("winning_prompts.json", json.dumps(winning_prompts, indent=2))
        zf.writestr("lineage.json", json.dumps(_lineage_summary(nodes), indent=2))
        zf.writestr("judge_votes.json", json.dumps(judge_votes, indent=2))
        zf.writestr("rubric.json", json.dumps(rubric_obj, indent=2))
        zf.writestr("calibration.json", json.dumps(calibration, indent=2))
        zf.writestr("invoke.py", invoke_py)
    return buf.getvalue()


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
