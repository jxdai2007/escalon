"""Codegen produces a runnable agent.py. Spec §3."""
from escalon.export.codegen import render_python_export


def test_render_produces_compilable_python():
    spec = {
        "agent_id": "humor_v3",
        "archetype": "solo",
        "task_description": "write dark-humor jokes",
        "blocks": [{
            "id": "draft", "name": "draft", "prompt": "Topic: {input}\nWrite a joke.",
            "model": "anthropic/claude-haiku-4-5",
            "max_tokens": 256, "temperature": 0.7, "meta": {},
        }],
        "tools": [], "meta": {},
    }
    text = render_python_export(spec=spec, loop_id="L1", score=0.696, baseline_score=0.55)
    assert "SPEC = {" in text
    assert "def run" in text or "async def run" in text
    assert "humor_v3" in text
    # Compiles as Python source
    compile(text, "agent.py", "exec")


def test_render_emits_tool_stubs_when_tools_nonempty():
    spec = {
        "agent_id": "rag_v2", "archetype": "tool-heavy", "task_description": "answer",
        "blocks": [{"id": "main", "name": "main", "prompt": "p",
                    "model": "anthropic/claude-haiku-4-5",
                    "max_tokens": 256, "temperature": 0.0, "meta": {}}],
        "tools": ["search", "lookup"], "meta": {},
    }
    text = render_python_export(spec=spec, loop_id="L1", score=0.7, baseline_score=0.5)
    assert "def search(" in text
    assert "def lookup(" in text
    assert "NotImplementedError" in text


def test_render_embeds_runtime_inline():
    """The export must contain runtime code inline; no `from escalon import` lines."""
    spec = {"agent_id": "x", "archetype": "solo", "task_description": "",
            "blocks": [], "tools": [], "meta": {}}
    text = render_python_export(spec=spec, loop_id="L1", score=0.5, baseline_score=0.5)
    assert "from escalon" not in text
    assert "import escalon" not in text
    assert "async def _call_llm" in text  # runtime inlined
