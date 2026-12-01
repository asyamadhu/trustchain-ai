from tests.conftest import ev, make_case
from trustchain.engine.aggregation import Item, conflict_mass
from trustchain.engine.decide import decide


def test_no_conflict_when_aligned():
    its = [Item("a", "a", True, 0.7, 0.9), Item("b", "b", True, 0.6, 0.95)]
    assert conflict_mass(its) == 0.0


def test_conflict_reported(registry, policy):
    p = decide(make_case(), [ev("consortium_alert", True), ev("velocity_graph", False)], registry, policy, 100.0)
    assert 0.0 < p["conflict"]["mass"] < 1.0
    assert p["conflict"]["for_fraud"] == ["consortium_alert"]
    assert p["conflict"]["for_legit"] == ["velocity_graph"]
