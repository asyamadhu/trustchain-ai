import json

import trustchain.engine.decide as dec
from tests.conftest import ev, make_case
from trustchain.core.schemas import Evidence
from trustchain.runtime import System
from trustchain.sim.live import LiveSim


def _evs():
    return [Evidence(source_id="device_risk", fired=True, observed_at=99.0),
            Evidence(source_id="consortium_alert", fired=True, observed_at=99.0),
            Evidence(source_id="velocity_graph", fired=False, observed_at=99.0)]


def test_honest_decisions_are_released_as_decided():
    s = System(samples=100)
    pkg = s.decide_case(make_case("g1", amount=900.0, prior=0.05), _evs(), 100.0)
    rel = s.audits[pkg["package_id"]]["release"]
    assert rel == {"verified": True, "gated": False, "action": pkg["action"], "failed": []}
    assert s.gate_stats == {"checked": 1, "held": 0}


def test_engine_bug_is_caught_before_release_and_held(monkeypatch):
    s = System(samples=100)
    real = dec.posterior
    monkeypatch.setattr(dec, "posterior", lambda prior, items: real(prior, sorted(items, key=lambda i: -abs(i.llr))[1:]))
    pkg = s.decide_case(make_case("g2", amount=900.0, prior=0.05), _evs(), 100.0)
    rel = s.audits[pkg["package_id"]]["release"]
    assert rel["gated"] and rel["action"] == "HOLD" and "selected_probability" in rel["failed"]
    assert s.ledger.get("g2")["action"] == "HOLD"               # what actually happened is what the ledger records
    assert s.gate_stats["held"] == 1
    row = s.db.query("SELECT payload FROM chain WHERE kind='decision' ORDER BY seq DESC LIMIT 1")[0]["payload"]
    assert json.loads(row)["package"]["package_hash"] == pkg["package_hash"]     # the engine's own output is kept as evidence


def test_gate_can_be_switched_off():
    s = System(samples=100)
    s.cfg["release_gate"] = {"verify": False}
    pkg = s.decide_case(make_case("g3"), _evs(), 100.0)
    assert s.audits[pkg["package_id"]]["release"]["verified"] is None


def test_live_bug_injection_holds_cases_and_fix_restores():
    sim = LiveSim(seed=9)
    try:
        for _ in range(80):
            sim._step()
        assert sim.system.gate_stats["held"] == 0
        assert sim.inject_bug()["ok"] and not sim.inject_bug()["ok"]
        for _ in range(40):
            sim._step()
        held = sim.system.gate_stats["held"]
        assert held > 20 and all(d["gated"] for d in list(sim.decisions)[-5:])
        assert sim.fix_bug()["ok"]
        for _ in range(30):
            sim._step()
        assert sim.system.gate_stats["held"] == held
    finally:
        sim.shutdown()
        assert dec.posterior.__name__ == "posterior"        # the global patch is always undone


def test_unverifiable_sample_count_is_refused_not_silently_held():
    import pytest
    with pytest.raises(ValueError):
        System(samples=50)
