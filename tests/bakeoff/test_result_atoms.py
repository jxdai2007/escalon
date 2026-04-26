"""Task 10 — BakeoffResult has 6 new atom fields; Bakeoff + BakeoffCreateRequest have budget."""

import pytest

from escalon.bakeoff.config import Bakeoff, BakeoffCreateRequest, BakeoffResult


def test_bakeoff_result_has_atom_fields():
    r = BakeoffResult(
        bakeoff_id="b1",
        task_id="t1",
        model="openai/gpt-4.1-mini",
        score=0.8,
        tokens_in=100,
        tokens_out=50,
        reasoning_tokens=5,
        model_cost_usd=0.001,
        cap_hit_pct=0.25,
        score_per_1k_tok=5.33,
    )
    assert r.tokens_in == 100
    assert r.tokens_out == 50
    assert r.reasoning_tokens == 5
    assert r.model_cost_usd == pytest.approx(0.001)
    assert r.cap_hit_pct == pytest.approx(0.25)
    assert r.score_per_1k_tok == pytest.approx(5.33)


def test_bakeoff_result_atom_fields_default_zero():
    r = BakeoffResult(
        bakeoff_id="b1", task_id="t1", model="m", score=0.5
    )
    assert r.tokens_in == 0
    assert r.tokens_out == 0
    assert r.reasoning_tokens == 0
    assert r.model_cost_usd == 0.0
    assert r.cap_hit_pct == 0.0
    assert r.score_per_1k_tok == 0.0


def test_bakeoff_has_budget_per_item_tokens():
    b = Bakeoff(id="b1", models=["m"])
    assert b.budget_per_item_tokens == 2048


def test_bakeoff_create_request_has_budget_per_item_tokens():
    from escalon.api.models import Rubric
    from escalon.bakeoff.config import BakeoffTask
    task = BakeoffTask(
        id="t1", title="t", task_type="gen", input="x",
        ideal_output_source="user", rubric=Rubric(criteria=[]),
    )
    req = BakeoffCreateRequest(
        source="task_list",
        tasks=[task],
        models=["m"],
        budget_per_item_tokens=4096,
    )
    assert req.budget_per_item_tokens == 4096
