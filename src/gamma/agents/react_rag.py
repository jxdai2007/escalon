"""Agent 3 — Tool-heavy ReAct RAG on HotpotQA. DESIGN §7.3.

Single LLM block in a tool-using loop. Tools:
  - search(query) — returns the top-matching paragraph from the bundled distractor pool
  - lookup(entity) — returns the paragraph whose title best matches `entity`

Expected diagnosis: retrieval noise (distractors), redundant tool calls, long
concatenated context. Meta-selector should pick context-compress + critic-insert +
self-refine on final answer.
"""

from __future__ import annotations

import json
import re
import string
from collections import Counter
from pathlib import Path
from typing import Any

from ..config import AGENT_BLOCK_MODEL
from ..eval.client import LLMClient
from .base import AgentSpec, Block, Trace, TraceStep, register_runner

REACT_TASK = (
    "Answer multi-hop factoid questions using the search and lookup tools. Chain "
    "2-3 lookups to combine facts across documents."
)

MAX_ITERS = 8


REACT_SYSTEM = """You are a ReAct agent answering factoid questions by tool use.

Tools:
  search(query: str)  -> returns the paragraph most relevant to `query`.
  lookup(entity: str) -> returns the paragraph whose title matches `entity`.
  answer(text: str)   -> emits your final answer and stops the loop.

On every turn, respond with STRICT JSON only, no preamble, no code fences:
{"thought": "what to do next", "action": {"name": "search"|"lookup"|"answer", "arg": "..."}}

Be decisive. Stop after 2-3 lookups and answer. Keep `thought` to one sentence.
Keep `answer` concise — a single phrase or name that matches the ground truth.
"""


def build_spec(model: str = AGENT_BLOCK_MODEL) -> AgentSpec:
    return AgentSpec(
        agent_id="rag",
        archetype="tool-heavy",
        task_description=REACT_TASK,
        blocks=[
            Block(
                id="react_agent",
                name="react_agent",
                prompt=REACT_SYSTEM,
                model=model,
                max_tokens=500,
                temperature=0.0,
            ),
        ],
        tools=["search", "lookup"],
        meta={"rubric_key": "rag", "max_iters": MAX_ITERS, "uses_retrieval": True},
    )


# --- Tool implementations over bundled HotpotQA context ---


def _normalize(s: str) -> str:
    s = s.lower()
    for ch in string.punctuation:
        s = s.replace(ch, " ")
    return " ".join(s.split())


def _paragraph_text(titles: list[str], sentences: list[list[str]], idx: int) -> str:
    """Stitch a single paragraph's sentences into one string."""
    t = titles[idx] if idx < len(titles) else ""
    sents = sentences[idx] if idx < len(sentences) else []
    body = " ".join(sents)
    return f"[{t}] {body}"


def _tf_score(query_toks: Counter[str], text: str) -> float:
    toks = Counter(_normalize(text).split())
    return sum(min(query_toks[w], toks.get(w, 0)) for w in query_toks)


def tool_search(query: str, titles: list[str], sentences: list[list[str]]) -> str:
    """Return the paragraph most relevant to `query` by term-frequency overlap."""
    qtoks = Counter(_normalize(query).split())
    if not titles:
        return "(no documents)"
    best_i = 0
    best_s = -1.0
    for i in range(len(titles)):
        text = _paragraph_text(titles, sentences, i)
        s = _tf_score(qtoks, text)
        if s > best_s:
            best_s = s
            best_i = i
    return _paragraph_text(titles, sentences, best_i)


def tool_lookup(entity: str, titles: list[str], sentences: list[list[str]]) -> str:
    """Return the paragraph whose title matches `entity` best."""
    q = _normalize(entity)
    qtoks = set(q.split())
    best_i = 0
    best_s = -1.0
    for i, t in enumerate(titles):
        tnorm = _normalize(t)
        ttoks = set(tnorm.split())
        # prefer exact substring match, else jaccard token overlap
        if q and q in tnorm:
            return _paragraph_text(titles, sentences, i)
        overlap = len(qtoks & ttoks) / max(len(qtoks | ttoks), 1)
        if overlap > best_s:
            best_s = overlap
            best_i = i
    return _paragraph_text(titles, sentences, best_i)


# --- ReAct loop ---

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _parse_step(raw: str) -> dict[str, Any] | None:
    m = _JSON_RE.search(raw)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


@register_runner("rag")
async def run_rag(spec: AgentSpec, input_row: dict[str, Any]) -> Trace:
    """Execute the ReAct agent on one HotpotQA row.

    Interprets Block.meta flags from strategy insertions:
      - is_summarizer=True: run once on context pool before the ReAct loop.
      - is_critic=True + critiques_block_id="react_agent": run after the loop;
        if behavior="revise_if_flagged" and critic flags, run one revision turn.

    input_row keys: id, question, answer, context_titles, context_sentences,
                    supporting_facts.
    """
    from .executor import execute_block

    client = LLMClient()

    # Find react_agent block by id; fall back to first block for backwards compat.
    react_agent = next((b for b in spec.blocks if b.id == "react_agent"), spec.blocks[0])

    titles: list[str] = list(input_row.get("context_titles", []))
    sentences: list[list[str]] = list(input_row.get("context_sentences", []))
    question: str = input_row["question"]

    history: list[str] = [f"QUESTION: {question}"]
    steps: list[TraceStep] = []
    final_answer = ""
    max_iters = int(spec.meta.get("max_iters", MAX_ITERS))

    # --- Pre-loop: run any summarizer block on the context pool ---
    summarizer = next((b for b in spec.blocks if b.meta.get("is_summarizer")), None)
    if summarizer is not None:
        context_blob = "\n\n".join(
            _paragraph_text(titles, sentences, i) for i in range(len(titles))
        )
        try:
            sum_res = await execute_block(
                summarizer,
                f"Summarize the following context:\n\n{context_blob}",
                client=client,
                task_description=spec.task_description,
            )
            summary_out = sum_res.output.strip()
        except Exception:
            summary_out = ""
        # Record the step regardless; titles/sentences left unchanged (simplest impl).
        steps.append(TraceStep(
            summarizer.id, summarizer.name,
            context_blob[:240], summary_out[:240],
            meta={"kind": "summarizer", "produced_summary": len(summary_out)},
        ))

    # --- ReAct loop ---
    for turn in range(max_iters):
        user = "\n\n".join(history) + "\n\nReturn the next action as strict JSON."
        res = await execute_block(
            react_agent,
            user,
            client=client,
            system_override=react_agent.prompt,
            task_description=spec.task_description,
        )
        raw = res.output
        obj = _parse_step(raw)
        if not obj:
            steps.append(TraceStep(react_agent.id, f"turn{turn}", "parse-fail", raw.strip(),
                                    meta={"turn": turn, "tool": "_parse_fail"}))
            break

        thought = str(obj.get("thought", ""))[:240]
        action = obj.get("action") or {}
        name = str(action.get("name", "")).lower()
        arg = str(action.get("arg", ""))

        if name == "answer":
            final_answer = arg.strip().strip('"')
            steps.append(TraceStep(react_agent.id, f"turn{turn}_answer",
                                    history[-1][:200], f"{thought} → answer: {final_answer}",
                                    meta={"turn": turn, "tool": "answer", "arg": arg}))
            break

        if name == "search":
            obs = tool_search(arg, titles, sentences)
        elif name == "lookup":
            obs = tool_lookup(arg, titles, sentences)
        else:
            obs = f"(unknown tool: {name})"

        obs_short = obs[:1200]
        history.append(
            f"THOUGHT: {thought}\nACTION: {name}({arg!r})\nOBSERVATION: {obs_short}"
        )
        steps.append(TraceStep(react_agent.id, f"turn{turn}_{name}",
                                arg[:200], obs_short[:200],
                                meta={"turn": turn, "tool": name, "arg": arg}))

    # --- Post-loop: run any critic block targeting react_agent ---
    critic = next(
        (b for b in spec.blocks
         if b.meta.get("is_critic") and b.meta.get("critiques_block_id") == "react_agent"),
        None,
    )
    if critic is not None:
        critic_input = (
            f"QUESTION:\n{question}\n\nANSWER:\n{final_answer}\n\nReview this."
        )
        try:
            critic_res = await execute_block(
                critic, critic_input, client=client,
                task_description=spec.task_description,
            )
            critic_out = critic_res.output.strip()
        except Exception:
            critic_out = ""
        steps.append(TraceStep(
            critic.id, critic.name,
            final_answer[:240], critic_out[:240],
            meta={"kind": "critic"},
        ))

        # Optionally revise on flag (capped at 1 extra turn).
        if (
            critic.meta.get("behavior") == "revise_if_flagged"
            and "flag" in critic_out.lower()[:200]
            and final_answer  # only revise if we have a prior answer
        ):
            revision_user = (
                "\n\n".join(history)
                + f"\n\nCRITIC FEEDBACK: {critic_out}\nReturn a final answer action as JSON."
            )
            try:
                rev_res = await execute_block(
                    react_agent, revision_user,
                    client=client,
                    system_override=react_agent.prompt,
                    task_description=spec.task_description,
                )
                rev_obj = _parse_step(rev_res.output)
                if rev_obj and str(rev_obj.get("action", {}).get("name", "")).lower() == "answer":
                    final_answer = str(rev_obj["action"].get("arg", final_answer)).strip().strip('"')
            except Exception:
                pass  # keep prior final_answer on any error
            steps.append(TraceStep(
                react_agent.id, f"{react_agent.name}_revised",
                critic_out[:240], final_answer,
                meta={"kind": "revision"},
            ))

    # Ground-truth check — exact match on normalized strings.
    gt = _normalize(str(input_row.get("answer", "")))
    ans_norm = _normalize(final_answer)
    passed = bool(ans_norm) and (ans_norm == gt or gt in ans_norm)

    return Trace(
        agent_id=spec.agent_id,
        input=input_row,
        steps=steps,
        final_output=final_answer,
        passed=passed,
        meta={
            "hotpot_id": input_row.get("id"),
            "gt_answer": input_row.get("answer"),
            "num_tool_calls": sum(1 for s in steps if s.meta.get("tool") in ("search", "lookup")),
            "num_turns": len(steps),
        },
    )


def load_batch(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows
