from escalon.eval.personas import load_personas, Persona


def test_personas_load_returns_at_least_15():
    personas = load_personas()
    assert len(personas) >= 15
    for p in personas:
        assert isinstance(p, Persona)
        assert p.name
        assert p.system
        assert len(p.system) > 50


def test_personas_have_unique_names():
    personas = load_personas()
    names = [p.name for p in personas]
    assert len(names) == len(set(names))
