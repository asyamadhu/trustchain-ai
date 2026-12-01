import json

from tests.conftest import ev, make_case
from trustchain.attribution.search import attribute
from trustchain.engine.decide import decide


def test_pair_found_when_no_single_source_explains_the_failure(registry, policy):
    """Fraud that three sources all missed. No single correction repairs it; certain pairs do."""
    p = json.loads(json.dumps(decide(
        make_case(amount=300.0, prior=0.003),
        [ev("device_risk", False), ev("consortium_alert", False), ev("velocity_graph", False)],
        registry, policy, 100.0)))
    assert p["action"] == "ALLOW"
    r = attribute(p, 1, policy)
    assert r["status"] == "identified"
    assert not any(v["neutralize_repairs"] or v["correct_repairs"] for v in r["sources"].values())
    pair_sets = [set(x["sources"]) for x in r["pairs"]]
    assert {"consortium_alert", "device_risk"} in pair_sets
    assert {"device_risk", "velocity_graph"} not in pair_sets     # two weak sources together are not enough
    assert r["sources"]["consortium_alert"]["label"] == "interacting"
