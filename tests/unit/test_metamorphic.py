import numpy as np

import trustchain.engine.decide as dec
from tests.conftest import ev, make_case
from trustchain.engine.aggregation import Item
from trustchain.engine.decide import decide
from trustchain.selfcheck import metamorphic


def _run(case, evs, registry, policy, now=100.0):
    base = decide(case, evs, registry, policy, now)
    return metamorphic.run(case, evs, registry, policy, now, base)


def test_honest_engine_passes_every_invariant(registry, policy):
    rng = np.random.default_rng(0)
    ids = ["device_risk", "velocity_graph", "geo_mismatch", "ip_reputation", "bureau_flag", "consortium_alert"]
    n = 0
    for k in range(60):
        chosen = [s for s in ids if rng.random() < 0.7]
        evs = [ev(s, bool(rng.random() < 0.4), 95.0 + float(rng.random())) for s in chosen]
        for r in _run(make_case(f"c{k}"), evs, registry, policy):
            assert r["ok"], (k, r)
            n += 1
    assert n > 150


def test_oldest_wins_bug_is_caught(registry, policy, monkeypatch):
    import builtins

    def oldest_first(items, key=None):               # a buggy tie-break: the OLDEST report supersedes the newer one
        items = list(items)
        if items and hasattr(items[0], "observed_at"):
            return builtins.sorted(items, key=lambda e: (-e.observed_at, e.source_id))
        return builtins.sorted(items, key=key)
    monkeypatch.setattr(dec, "sorted", oldest_first, raising=False)
    evs = [ev("device_risk", True, 95.0), ev("bureau_flag", False, 96.0)]
    base = dec.decide(make_case(), evs, registry, policy, 100.0)
    res = metamorphic.run(make_case(), evs, registry, policy, 100.0, base)
    assert any(r["name"] == "older_report" and not r["ok"] for r in res)


def test_wrong_direction_likelihood_is_caught(registry, policy, monkeypatch):
    real = Item.llr.fget
    monkeypatch.setattr(Item, "llr", property(lambda self: -real(self) if self.source_id == "device_risk" else real(self)))
    evs = [ev("device_risk", True, 95.0), ev("bureau_flag", False, 95.0)]
    base = dec.decide(make_case(), evs, registry, policy, 100.0)
    # the checker's own direction test uses the declared Se/Sp, so a sign bug inside the engine shows up as a violation
    res = metamorphic.run(make_case(), evs, registry, policy, 100.0, base)
    assert any(r["name"] == "monotone" and not r["ok"] for r in res)


def test_runtime_counts_and_reports(tmp_path):
    from trustchain.core.schemas import Evidence
    from trustchain.runtime import System
    s = System(samples=100)
    s.cfg["metamorphic"] = {"every": 1}
    for k in range(5):
        s.decide_case(make_case(f"m{k}"), [Evidence(source_id="device_risk", fired=bool(k % 2), observed_at=99.0)], 100.0 + k)
    assert s.meta["runs"] == 5 and s.meta["checked"] >= 15 and s.meta["failed"] == 0
