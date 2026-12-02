import copy
import json

import numpy as np

from tests.conftest import ev, make_case
from trustchain.audit.anchoring import check_anchors
from trustchain.audit.canonical import canonical_hash
from trustchain.runtime import System


def anchors(s, pkg):
    return check_anchors(json.loads(json.dumps(pkg)), s.chain, s.snapshots)


def failed(r):
    return {c["name"] for c in r["checks"] if not c["ok"]}


def rehash(p):
    p["package_hash"] = canonical_hash({k: v for k, v in p.items() if k != "package_hash"})
    return p


def test_genuine_package_is_anchored():
    s = System()
    p = s.decide_case(make_case("a1"), [ev("consortium_alert", True)], 100.0)
    r = anchors(s, p)
    assert r["ok"], r


def test_forged_package_with_valid_hash_is_not_the_one_on_the_chain():
    s = System()
    p = copy.deepcopy(s.decide_case(make_case("a2"), [ev("consortium_alert", True)], 100.0))
    p["p"] = 0.0001                               # the forger changes the outcome and re-hashes everything
    rehash(p)
    assert "same_as_issued" in failed(anchors(s, p))


def test_package_that_never_existed_is_rejected():
    s = System()
    p = copy.deepcopy(s.decide_case(make_case("a3"), [], 100.0))
    p["package_id"] = "pkg_never"
    assert failed(anchors(s, p)) == {"on_chain"}


def test_commitment_to_other_parameters_is_caught():
    s = System()
    p = copy.deepcopy(s.decide_case(make_case("a4"), [ev("consortium_alert", True)], 100.0))
    p["commitments"]["params_hash"] = "0" * 64
    r = anchors(s, p)
    assert "same_as_issued" in failed(r)                       # not what was written to the chain


def test_trust_state_follows_breaker_events_and_learning_snapshots():
    s = System()
    broken = lambda sid, truth, t: (False if sid == "device_risk" else bool(truth))  # noqa: E731
    s.run_probes(broken, 6000.0, np.random.default_rng(0))
    p = s.decide_case(make_case("a5"), [ev("device_risk", True, 5990.0)], 6001.0)
    assert p["commitments"]["snapshot_version"] == 1
    r = anchors(s, p)
    assert r["ok"], r
    assert any(e["kind"] == "breaker" for e in s.chain.entries())
    s.rollback(1, 6002.0)
    p2 = s.decide_case(make_case("a6"), [], 6003.0)
    assert anchors(s, p2)["ok"]


def test_tampered_stored_snapshot_is_caught():
    s = System()
    p = s.decide_case(make_case("a7"), [ev("consortium_alert", True)], 100.0)
    s.db.execute("UPDATE snapshots SET params=replace(params, '\"se_a\"', '\"se_a \"') WHERE version=1")
    assert failed(anchors(s, p)) & {"snapshot_content", "evidence_uses_snapshot"}
