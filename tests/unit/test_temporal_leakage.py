from tests.conftest import ev, make_case
from trustchain.engine.decide import decide


def test_future_evidence_rejected(registry, policy):
    p = decide(make_case(), [ev("device_risk", True, observed_at=500.0)], registry, policy, 100.0)
    assert p["evidence"][0]["reason"] == "future_evidence"
    assert abs(p["p"] - 0.02) < 1e-9


def test_stale_evidence_rejected(registry, policy):
    p = decide(make_case(), [ev("velocity_graph", True, observed_at=0.0)], registry, policy, 5000.0)
    assert p["evidence"][0]["reason"] == "stale"
    assert p["evidence"][0]["state"] == "fetched_rejected"
