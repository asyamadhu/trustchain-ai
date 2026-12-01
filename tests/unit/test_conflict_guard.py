import copy

from tests.conftest import ev, make_case
from trustchain.core.schemas import Policy
from trustchain.engine.decide import decide
from trustchain.verifier.replay import replay

GUARD = {"threshold": 0.5, "min_weight": 1.0, "min_action": "STEP_UP"}
CONFLICT = [ev("geo_mismatch", True), ev("consortium_alert", False)]


def guarded_policy(policy, **kw):
    d = policy.snapshot()
    d["conflict_guard"] = dict(GUARD, **kw)
    return Policy(**d)


def test_default_policy_has_the_guard_off(registry, policy):
    p = decide(make_case(), CONFLICT, registry, policy, 100.0)
    assert p["guard"] == {"enabled": False, "triggered": False} and p["action"] == "ALLOW"
    assert replay(p)["ok"]


def test_guard_raises_lenient_action_under_strong_conflict(registry, policy):
    policy = guarded_policy(policy)
    p = decide(make_case(), CONFLICT, registry, policy, 100.0)
    assert p["guard"]["triggered"] and p["guard"]["cost_optimal_action"] == "ALLOW"
    assert p["action"] == "STEP_UP"
    assert replay(p)["ok"]


def test_guard_off_means_cost_matrix_only(registry, policy):
    on = decide(make_case(), CONFLICT, registry, guarded_policy(policy), 100.0)
    off = decide(make_case(), CONFLICT, registry, policy, 100.0)
    assert on["guard"]["cost_optimal_action"] == off["action"] == "ALLOW" and on["action"] != off["action"]


def test_guard_ignores_weak_evidence_and_aligned_evidence(registry, policy):
    p = decide(make_case(), [ev("geo_mismatch", True), ev("device_risk", True)], registry, guarded_policy(policy), 100.0)
    assert not p["guard"]["triggered"]
    p2 = decide(make_case(), CONFLICT, registry, guarded_policy(policy, min_weight=99.0), 100.0)
    assert not p2["guard"]["triggered"] and p2["action"] == "ALLOW"


def test_guard_never_lowers_an_action(registry, policy):
    p = decide(make_case(amount=50000.0), CONFLICT, registry, guarded_policy(policy), 100.0)
    order = ["ALLOW", "STEP_UP", "HOLD", "ESCALATE"]
    assert order.index(p["action"]) >= order.index(p["guard"]["cost_optimal_action"])


def test_verifier_catches_a_hidden_guard_override(registry, policy):
    p = copy.deepcopy(decide(make_case(), CONFLICT, registry, guarded_policy(policy), 100.0))
    p["action"] = "ALLOW"                       # pretend the guard never fired
    from trustchain.audit.canonical import canonical_hash
    p["package_hash"] = canonical_hash({k: v for k, v in p.items() if k != "package_hash"})
    r = replay(p)
    assert not r["ok"] and any(c["name"] in ("action", "conflict_guard") and not c["ok"] for c in r["checks"])
