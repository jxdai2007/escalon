"""Agentic-selector tool layer: OpenAI tool definitions + dispatcher.

Tools split into:
  - search (key-gated, soft fallback per spec Q9)
  - reflection (always-on, see Task 10)
  - output (always-on, see Task 11)

Each dispatched tool emits events via context["emit"] so the frontend rail
renders live updates.
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Callable

from .. import tools as _tools_module


ATOMIC_STRATEGIES = frozenset({
    "prompt-rewrite", "critic-insert", "self-consistency", "self-refine", "context-compress",
})

ALLOWED_HYPERPARAMS: dict[str, dict] = {
    # name -> {type: type-checker fn, max?: numeric_limit}
    "max_iters":            {"type": int,   "max": 8},
    "self_consistency_n":   {"type": int,   "max": 7},
    "aggregator":           {"type": str,   "values": {"majority", "exact_match", "llm_vote"}},
    "judge_model":          {"type": str,   "max_len": 200},
    "critic_prompt":        {"type": str,   "max_len": 2000},
    "new_prompt_directive": {"type": str,   "max_len": 2000},
}


def validate_composed_plan(
    plan: list[dict],
    *,
    valid_block_ids: set[str],
) -> tuple[bool, str]:
    """Return (ok, error_message). Validates atomic-only rule + hyperparam allowlist."""
    if not isinstance(plan, list) or not plan:
        return False, "plan must be a non-empty list"
    for i, move in enumerate(plan):
        if not isinstance(move, dict):
            return False, f"plan[{i}] must be a dict"
        strat = move.get("strategy")
        if strat not in ATOMIC_STRATEGIES:
            return False, f"plan[{i}].strategy {strat!r} not in atomic library {sorted(ATOMIC_STRATEGIES)}"
        target = move.get("target")
        if target not in valid_block_ids:
            return False, f"plan[{i}].target {target!r} not a valid block id; valid: {sorted(valid_block_ids)}"
        hp = move.get("hyperparams") or {}
        if not isinstance(hp, dict):
            return False, f"plan[{i}].hyperparams must be a dict"
        for k, v in hp.items():
            spec = ALLOWED_HYPERPARAMS.get(k)
            if spec is None:
                return False, f"plan[{i}].hyperparams.{k} is not in allowlist {sorted(ALLOWED_HYPERPARAMS.keys())}"
            t = spec["type"]
            if not isinstance(v, t):
                return False, f"plan[{i}].hyperparams.{k} must be {t.__name__}"
            if "max" in spec and isinstance(v, (int, float)) and v > spec["max"]:
                return False, f"plan[{i}].hyperparams.{k}={v} exceeds max {spec['max']}"
            if "max_len" in spec and isinstance(v, str) and len(v) > spec["max_len"]:
                return False, f"plan[{i}].hyperparams.{k} length {len(v)} exceeds max {spec['max_len']}"
            if "values" in spec and v not in spec["values"]:
                return False, f"plan[{i}].hyperparams.{k}={v!r} not in {sorted(spec['values'])}"
    return True, "ok"


@dataclass
class RegisteredTool:
    """One tool available to the agentic selector."""
    name: str
    definition: dict           # OpenAI tools-spec entry
    handler: Callable[..., Any]  # async (arguments, context) -> dict


@dataclass
class ToolRegistry:
    """Collection of tools; gated by environment at construction time."""
    tools: list[RegisteredTool]

    def tool_definitions_by_name(self) -> dict[str, dict]:
        return {t.name: t.definition for t in self.tools}

    def tool_definitions_list(self) -> list[dict]:
        return [t.definition for t in self.tools]

    def get(self, name: str) -> RegisteredTool | None:
        for t in self.tools:
            if t.name == name:
                return t
        return None


# ─────────────────────────────────────────────────────────────────────────
# Search-tool definitions
# ─────────────────────────────────────────────────────────────────────────

def _search_def(name: str, description: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "search query, 4-8 words"},
                    "n": {"type": "integer", "description": "max results", "default": 3},
                },
                "required": ["query"],
            },
        },
    }


def _hit_to_finding(h: Any, query: str) -> dict:
    """Normalize various hit types (PaperHit, WebHit, CodeHit) into the discovery_finding payload shape."""
    return {
        "title": getattr(h, "title", "(untitled)"),
        "source_url": getattr(h, "source_url", getattr(h, "url", "")),
        "excerpt": getattr(h, "excerpt", "") or "",
        "authority_score": getattr(h, "authority_score", 0.0),
        "authority_components": getattr(h, "authority_components", {}) or {},
        "query": query,
    }


async def _handle_search(
    fn,
    arguments: dict,
    context: dict,
    *,
    tool_name: str,
) -> dict:
    """Generic search-tool handler — calls underlying search fn and emits events."""
    query = arguments.get("query", "")
    n = arguments.get("n", 3)
    emit = context.get("emit")
    if emit:
        emit("discovery_started", {"query": query, "trigger": "agentic", "tool": tool_name})

    try:
        hits = await fn(query, n=n)
    except Exception as e:
        if emit:
            emit("discovery_completed", {"query": query, "n_findings": 0,
                                         "error": f"{type(e).__name__}: {e}"})
        return {"error": f"{type(e).__name__}: {e}", "findings": []}

    findings = [_hit_to_finding(h, query) for h in hits]
    if emit:
        for f in findings:
            emit("discovery_finding", f)
        emit("discovery_completed", {"query": query, "n_findings": len(findings)})

    return {"findings": findings}


def _arxiv_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_tools_module.arxiv_search, arguments, context, tool_name="arxiv_search")


def _web_search_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_tools_module.web_search, arguments, context, tool_name="web_search")


def _github_handler(arguments: dict, context: dict) -> Any:
    return _handle_search(_tools_module.github_code_search, arguments, context, tool_name="github_code_search")


async def _fetch_url_handler(arguments: dict, context: dict) -> dict:
    url = arguments.get("url", "")
    max_chars = arguments.get("max_chars", 20000)
    try:
        content = await _tools_module.fetch_url(url, max_bytes=max_chars)
        return {"content": content, "url": url}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}", "url": url}


def _fetch_url_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Fetch a web page or paper URL and return up to max_chars of text. Use after arxiv_search/web_search to read content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "max_chars": {"type": "integer", "default": 20000},
                },
                "required": ["url"],
            },
        },
    }


# ─────────────────────────────────────────────────────────────────────────
# Reflection tools
# ─────────────────────────────────────────────────────────────────────────

def _read_lineage_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "read_lineage",
            "description": "Read a prior variant's spec, score, per-criterion scores, and last 3 failure traces.",
            "parameters": {
                "type": "object",
                "properties": {
                    "version_id": {"type": "string"},
                },
                "required": ["version_id"],
            },
        },
    }


async def _read_lineage_handler(arguments: dict, context: dict) -> dict:
    """Read a lineage node from the conn passed in context."""
    import json as _json
    conn = context.get("conn")
    if conn is None:
        return {"error": "no conn in context"}
    version_id = arguments.get("version_id", "")
    row = conn.execute(
        "SELECT id, parent_id, score, version_json, failure_reason "
        "FROM lineage_nodes WHERE id = ?",
        (version_id,),
    ).fetchone()
    if row is None:
        return {"error": f"version {version_id!r} not found"}
    return {
        "version_id": row["id"],
        "parent_id": row["parent_id"],
        "score": row["score"],
        "spec": _json.loads(row["version_json"]) if row["version_json"] else None,
        "failure_reason": row["failure_reason"],
    }


def _read_council_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "read_council_breakdown",
            "description": "Read per-persona and per-model score breakdown for a variant. Use to diagnose council disagreement.",
            "parameters": {
                "type": "object",
                "properties": {
                    "variant_id": {"type": "string"},
                },
                "required": ["variant_id"],
            },
        },
    }


async def _read_council_handler(arguments: dict, context: dict) -> dict:
    """Reads council scoring data persisted alongside the variant.

    Council persistence is opportunistic — the column doesn't exist in the
    base lineage_nodes schema. We probe for it and return a clean error if
    absent so the agent can adapt instead of crashing the loop.
    """
    import json as _json
    import sqlite3 as _sqlite3

    conn = context.get("conn")
    if conn is None:
        return {"error": "no conn in context"}
    variant_id = arguments.get("variant_id", "")

    # Probe column presence — graceful when the schema doesn't include it.
    cols = {c[1] for c in conn.execute("PRAGMA table_info(lineage_nodes)").fetchall()}
    if "council_scores_json" not in cols:
        return {"error": "council_scores_json not persisted on lineage_nodes (schema does not record per-variant council breakdowns yet)"}

    try:
        row = conn.execute(
            "SELECT council_scores_json FROM lineage_nodes WHERE id = ?",
            (variant_id,),
        ).fetchone()
    except _sqlite3.OperationalError as e:
        return {"error": f"sqlite error: {e}"}

    if row is None or not row["council_scores_json"]:
        return {"error": f"no council data for {variant_id!r}"}
    return {"council": _json.loads(row["council_scores_json"]), "variant_id": variant_id}


def _read_proposal_library_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "read_proposal_library",
            "description": "List composed strategies discovered in prior iters of this loop. Each has a name, plan, source URLs, pick_count, win_count.",
            "parameters": {"type": "object", "properties": {}},
        },
    }


async def _read_proposal_library_handler(arguments: dict, context: dict) -> dict:
    """Returns ProposalLibrary records for the loop in context."""
    from ..loop.proposal_library import ProposalLibrary
    conn = context.get("conn")
    loop_id = context.get("loop_id")
    if conn is None or loop_id is None:
        return {"error": "no conn/loop_id in context"}
    lib = ProposalLibrary(conn=conn, loop_id=loop_id)
    return {
        "proposals": [
            {
                "name": r.name,
                "description": r.description,
                "plan": r.plan,
                "source_urls": r.source_urls,
                "rationale": r.rationale,
                "pick_count": r.pick_count,
                "win_count": r.win_count,
            }
            for r in lib.list()
        ]
    }


# ─────────────────────────────────────────────────────────────────────────
# Output tools
# ─────────────────────────────────────────────────────────────────────────

def _propose_composition_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "propose_composition",
            "description": "Register a NEW named composed strategy in this loop's proposal library so future iterations can pick it. Plan must use only atomic strategies with allowed hyperparams. Idempotent on name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "short snake_case identifier"},
                    "description": {"type": "string"},
                    "plan": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "strategy": {"type": "string"},
                                "target": {"type": "string"},
                                "hyperparams": {"type": "object"},
                            },
                            "required": ["strategy", "target"],
                        },
                    },
                    "source_urls": {"type": "array", "items": {"type": "string"}},
                    "rationale": {"type": "string"},
                },
                "required": ["name", "description", "plan", "rationale"],
            },
        },
    }


async def _propose_composition_handler(arguments: dict, context: dict) -> dict:
    """Validate plan, register in proposal library, emit strategy_proposed event."""
    from ..loop.proposal_library import ProposalLibrary

    valid_blocks = set(context.get("valid_block_ids", []))
    plan = arguments.get("plan", [])
    ok, err = validate_composed_plan(plan, valid_block_ids=valid_blocks)
    if not ok:
        return {"error": f"plan invalid: {err}"}

    name = arguments.get("name", "")
    description = arguments.get("description", "")
    source_urls = arguments.get("source_urls", []) or []
    rationale = arguments.get("rationale", "")

    conn = context.get("conn")
    loop_id = context.get("loop_id")
    if conn is None or loop_id is None:
        return {"error": "no conn/loop_id in context"}

    lib = ProposalLibrary(conn=conn, loop_id=loop_id)
    lib.register(
        name=name, description=description, plan=plan,
        source_urls=source_urls, rationale=rationale,
    )

    emit = context.get("emit")
    if emit:
        emit("strategy_proposed", {
            "proposal_id": f"{loop_id}:{name}",
            "name": name,
            "description": description,
            "estimated_effort": "composed",
            "authority_score": 0.0,  # composed strategies don't have authority scores
            "source_urls": source_urls,
            "rationale": rationale,
            "status": "auto_injected",
        })
    return {"registered": True, "name": name}


def _final_picks_def() -> dict:
    return {
        "type": "function",
        "function": {
            "name": "final_picks",
            "description": "Terminate the agentic loop. Emit the picks for the engine to execute, plus a research_trace for telemetry. Each pick has kind='atomic' or kind='composed' (with inline plan). Composed picks are validated.",
            "parameters": {
                "type": "object",
                "properties": {
                    "picks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "kind": {"type": "string", "enum": ["atomic", "composed"]},
                                "strategy": {"type": "string"},
                                "target": {"type": "string"},
                                "rationale": {"type": "string"},
                                "hyperparams": {"type": "object"},
                                "name": {"type": "string"},
                                "plan": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "strategy": {"type": "string"},
                                            "target": {"type": "string"},
                                            "hyperparams": {"type": "object"},
                                        },
                                        "required": ["strategy", "target"],
                                    },
                                },
                                "source_urls": {"type": "array", "items": {"type": "string"}},
                                "expected_gain": {"type": "number"},
                            },
                            "required": ["kind"],
                        },
                    },
                    "research_trace": {
                        "type": "object",
                        "properties": {
                            "queries_run": {"type": "array", "items": {"type": "string"}},
                            "papers_read": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "url": {"type": "string"},
                                        "key_insight": {"type": "string"},
                                    },
                                },
                            },
                            "library_proposals_consulted": {"type": "array", "items": {"type": "string"}},
                            "synthesis_reasoning": {"type": "string"},
                        },
                    },
                },
                "required": ["picks", "research_trace"],
            },
        },
    }


async def _final_picks_handler(arguments: dict, context: dict) -> dict:
    """Validate composed picks inline; mark loop as terminating."""
    valid_blocks = set(context.get("valid_block_ids", []))
    picks = arguments.get("picks", [])
    if not isinstance(picks, list) or not picks:
        return {"error": "picks must be a non-empty list"}

    for i, p in enumerate(picks):
        kind = p.get("kind")
        if kind == "atomic":
            strat = p.get("strategy")
            if strat not in ATOMIC_STRATEGIES:
                return {"error": f"picks[{i}].strategy {strat!r} not atomic"}
            if p.get("target") not in valid_blocks:
                return {"error": f"picks[{i}].target invalid"}
        elif kind == "composed":
            ok, err = validate_composed_plan(p.get("plan", []), valid_block_ids=valid_blocks)
            if not ok:
                return {"error": f"picks[{i}] composed plan invalid: {err}"}
        else:
            return {"error": f"picks[{i}].kind {kind!r} must be 'atomic' or 'composed'"}

    return {
        "terminating": True,
        "picks": picks,
        "research_trace": arguments.get("research_trace", {}),
    }


# ─────────────────────────────────────────────────────────────────────────
# Registry construction
# ─────────────────────────────────────────────────────────────────────────

def build_tool_registry(*, env: dict[str, str] | None = None) -> ToolRegistry:
    """Build a ToolRegistry honoring env-key gating per spec Q9.

    Args:
        env: dict to check for keys (default os.environ).
    """
    env = env if env is not None else dict(os.environ)
    tools: list[RegisteredTool] = []

    # arxiv — always available (anonymous works)
    tools.append(RegisteredTool(
        name="arxiv_search",
        definition=_search_def(
            "arxiv_search",
            "Search arXiv for academic papers matching a query. Returns up to n results with authority scores.",
        ),
        handler=_arxiv_handler,
    ))

    # fetch_url — always available
    tools.append(RegisteredTool(
        name="fetch_url",
        definition=_fetch_url_def(),
        handler=_fetch_url_handler,
    ))

    # web_search — gated by BRAVE_API_KEY
    if env.get("BRAVE_API_KEY"):
        tools.append(RegisteredTool(
            name="web_search",
            definition=_search_def(
                "web_search",
                "Search the web (Brave) for blog posts, tutorials, or non-academic resources.",
            ),
            handler=_web_search_handler,
        ))

    # github_code_search — gated by GITHUB_TOKEN (anon also works at low rate; keep gated for now)
    if env.get("GITHUB_TOKEN"):
        tools.append(RegisteredTool(
            name="github_code_search",
            definition=_search_def(
                "github_code_search",
                "Search GitHub code for working implementations of a technique.",
            ),
            handler=_github_handler,
        ))

    # Reflection tools — always available
    tools.append(RegisteredTool(
        name="read_lineage", definition=_read_lineage_def(),
        handler=_read_lineage_handler,
    ))
    tools.append(RegisteredTool(
        name="read_council_breakdown", definition=_read_council_def(),
        handler=_read_council_handler,
    ))
    tools.append(RegisteredTool(
        name="read_proposal_library", definition=_read_proposal_library_def(),
        handler=_read_proposal_library_handler,
    ))

    # Output tools — always available
    tools.append(RegisteredTool(
        name="propose_composition", definition=_propose_composition_def(),
        handler=_propose_composition_handler,
    ))
    tools.append(RegisteredTool(
        name="final_picks", definition=_final_picks_def(),
        handler=_final_picks_handler,
    ))

    return ToolRegistry(tools=tools)


# ─────────────────────────────────────────────────────────────────────────
# Dispatcher
# ─────────────────────────────────────────────────────────────────────────

async def dispatch_tool(
    *,
    registry: ToolRegistry,
    name: str,
    arguments: dict,
    context: dict,
) -> dict:
    """Look up a tool by name and call its handler.

    Returns either a success dict or `{"error": "..."}` for the agent to recover from.
    Tools that aren't registered (key missing) return a clear `error` payload
    explaining which key is missing.
    """
    t = registry.get(name)
    if t is None:
        return {"error": _missing_tool_error(name)}
    res = t.handler(arguments, context)
    if asyncio.iscoroutine(res):
        res = await res
    return res


def _missing_tool_error(name: str) -> str:
    return {
        "web_search": "tool 'web_search' not available — set BRAVE_API_KEY to enable Brave web search",
        "github_code_search": "tool 'github_code_search' not available — set GITHUB_TOKEN to enable",
    }.get(name, f"tool {name!r} not registered")
