from escalon.loop.config import LoopConfig


def test_default_evaluator_is_rubric():
    cfg = LoopConfig.model_construct()
    assert cfg.evaluator == "rubric"


def test_dict_evaluator_accepted():
    cfg = LoopConfig.model_construct(evaluator={"name": "stacked", "members": [["rubric", 1.0]]})
    assert cfg.evaluator["name"] == "stacked"
