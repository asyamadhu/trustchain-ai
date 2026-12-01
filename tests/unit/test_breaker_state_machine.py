from trustchain.core.config import load_default
from trustchain.core.schemas import TrustState
from trustchain.probes.breaker import Breaker
from trustchain.probes.health import ProbeHealth

CFG = dict(load_default()["breaker"], confirm_rounds=1)
SID = "device_risk"


def feed(h, se, sp, n=20):
    for i in range(n):
        h.record(SID, 1, i < se * n)
        h.record(SID, 0, i >= sp * n)


def test_full_cycle_with_hysteresis(registry):
    h = ProbeHealth(registry, window=40)   # undated probes: count-based window
    b = Breaker(registry, h, CFG)
    feed(h, 0.7, 0.9, 40)
    assert b.evaluate(SID, 0.0) == TrustState.TRUSTED
    feed(h, 0.1, 0.9, 40)                       # source silently breaks
    assert b.evaluate(SID, 100.0) == TrustState.QUARANTINED
    assert b.evaluate(SID, 200.0) == TrustState.QUARANTINED          # cooldown not over
    assert b.evaluate(SID, 100.0 + CFG["cooldown_s"]) == TrustState.RETESTING
    assert b.evaluate(SID, 1000.0) == TrustState.RETESTING           # not enough fresh probes
    feed(h, 0.1, 0.9, 20)                                            # still broken
    assert b.evaluate(SID, 1100.0) == TrustState.QUARANTINED
    b.evaluate(SID, 1100.0 + 2 * CFG["cooldown_s"])  # backoff: second wait is doubled
    feed(h, 0.7, 0.9, 40)                                            # fixed
    assert b.evaluate(SID, 2400.0) == TrustState.TRUSTED
    assert [e["to"] for e in b.events] == ["quarantined", "retesting", "quarantined", "retesting", "trusted"]


def test_quarantined_evidence_is_ignored_by_engine(registry, policy):
    from tests.conftest import ev, make_case
    from trustchain.engine.decide import decide
    registry.trust[SID] = TrustState.QUARANTINED
    p = decide(make_case(), [ev(SID, True)], registry, policy, 100.0)
    assert p["evidence"][0]["reason"] == "source_not_trusted"
    assert abs(p["p"] - 0.02) < 1e-9


def test_confirmation_rounds_prevent_one_off_trips(registry):
    h = ProbeHealth(registry, window=40)   # undated probes: count-based window
    b = Breaker(registry, h, dict(CFG, confirm_rounds=3))
    feed(h, 0.1, 0.9, 40)
    assert b.evaluate(SID, 1.0) == TrustState.TRUSTED
    assert b.evaluate(SID, 2.0) == TrustState.TRUSTED
    assert b.evaluate(SID, 3.0) == TrustState.QUARANTINED
