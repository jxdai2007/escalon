from escalon.eval.rubric import RUBRIC_PRESET_6DIM
from escalon.api.models import Rubric


def test_rubric_preset_6dim_has_six_criteria():
    assert isinstance(RUBRIC_PRESET_6DIM, Rubric)
    assert len(RUBRIC_PRESET_6DIM.criteria) == 6
    names = [c.name for c in RUBRIC_PRESET_6DIM.criteria]
    assert names == ["Impact", "Depth", "Usability", "Creativity", "Demo-Ceiling", "Feasibility"]
    for c in RUBRIC_PRESET_6DIM.criteria:
        assert c.weight == 1.0
        assert c.description
