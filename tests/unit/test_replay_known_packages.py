import copy
import json

from tests.conftest import ev, make_case
from trustchain.engine.decide import decide
from trustchain.verifier.report import verify_package


def pkg(registry, policy):
    evs = [ev("device_risk", True), ev("geo_mismatch", True), ev("ip_reputation", True),
           ev("velocity_graph", False), ev("bureau_flag", True, observed_at=0.0)]
    return json.loads(json.dumps(decide(make_case(), evs, registry, policy, 100.0)))


def test_honest_package_verifies(registry, policy):
    r = verify_package(pkg(registry, policy))
    assert r["ok"], [c for c in r["replay"]["checks"] if not c["ok"]]


def test_tampered_fields_fail(registry, policy):
    base = pkg(registry, policy)
    for mutate in (
        lambda p: p.update(p=0.001),
        lambda p: p.update(action="ALLOW" if p["action"] != "ALLOW" else "HOLD"),
        lambda p: p["case"].update(amount=1.0),
        lambda p: p["evidence"][0].update(fired=not p["evidence"][0]["fired"]),
        lambda p: p["policy"]["actions"]["HOLD"].update(op=0.0),
        lambda p: p["methods"]["C"].update(p=0.5),
    ):
        p = copy.deepcopy(base)
        mutate(p)
        assert not verify_package(p)["ok"]


def test_rehashed_lie_still_fails_replay(registry, policy):
    """Attacker changes the decision AND recomputes package_hash; replay arithmetic still catches it."""
    from trustchain.verifier.replay import chash
    p = pkg(registry, policy)
    p["p"] = 0.0001
    p["package_hash"] = chash({k: v for k, v in p.items() if k != "package_hash"})
    r = verify_package(p)
    assert not r["ok"]
    assert any(c["name"] in ("selected_probability", "action") and not c["ok"] for c in r["replay"]["checks"])


def test_state_rule_lie_detected(registry, policy):
    """Claiming stale evidence was 'used' is caught by the rule check."""
    from trustchain.verifier.replay import chash
    p = pkg(registry, policy)
    # force a lie: mark an over-age item as used
    for e in p["evidence"]:
        if e["source_id"] == "bureau_flag":
            e["observed_at"] = -999999.0
            e["state"], e["reason"] = "used", "independent"
    p["hashes"]["evidence"] = chash(p["evidence"])
    p["package_hash"] = chash({k: v for k, v in p.items() if k != "package_hash"})
    assert not verify_package(p)["ok"]


def test_ablation_and_omission_present(registry, policy):
    r = verify_package(pkg(registry, policy))
    assert r["ablation"]["rows"]
    assert "material_omissions" in r["omissions"]
