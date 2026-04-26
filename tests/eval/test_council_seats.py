from escalon.eval.council import CouncilConfig, assign_seats


def test_default_council_has_30_seats():
    cfg = CouncilConfig()
    seats = assign_seats(cfg)
    assert len(seats) == 30


def test_seats_are_deterministic_per_seed():
    cfg = CouncilConfig(seed=42)
    a = assign_seats(cfg)
    b = assign_seats(cfg)
    assert a == b


def test_seats_change_with_seed():
    a = assign_seats(CouncilConfig(seed=1))
    b = assign_seats(CouncilConfig(seed=2))
    assert a != b


def test_explicit_seats_override():
    cfg = CouncilConfig(seats=10, seed=0)
    seats = assign_seats(cfg)
    assert len(seats) == 10


def test_seats_distribute_across_models():
    cfg = CouncilConfig(seed=0)
    seats = assign_seats(cfg)
    models_used = {s.model for s in seats}
    assert len(models_used) == 10
