import json

from tests.conftest import ev, make_case
from trustchain.attribution.reports import render
from trustchain.attribution.search import attribute
from trustchain.engine.decide import decide


def pkg(registry, policy, evs, prior=0.05, amount=800.0):
    return json.loads(json.dumps(decide(make_case(amount=amount, prior=prior), evs, registry, policy, 100.0)))


def test_silent_failure_is_pinned_on_the_broken_source(registry, policy):
    """Fraud case. consortium_alert (trusted, but silently broken) says 'all clear'; the others are quiet."""
    p = pkg(registry, policy, [ev("consortium_alert", False), ev("device_risk", True)])
    assert p["action"] in ("ALLOW", "STEP_UP")
    r = attribute(p, 1, policy)
    assert r["status"] == "identified"
    assert r["sources"]["consortium_alert"]["label"] in ("necessary", "individually_sufficient")
    assert "consortium_alert" in render(r)["headline"]


def test_no_failure_when_decision_was_right(registry, policy):
    p = pkg(registry, policy, [ev("device_risk", False)])
    assert attribute(p, 0, policy)["status"] == "no_failure"


def test_unverifiable_without_label(registry, policy):
    p = pkg(registry, policy, [ev("device_risk", False)])
    assert attribute(p, None, policy)["status"] == "unverifiable"


def test_failure_without_evidence_is_unidentified(registry, policy):
    p = pkg(registry, policy, [], prior=0.01)
    assert attribute(p, 1, policy)["status"] == "unidentified"
