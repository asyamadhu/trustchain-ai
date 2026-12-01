import numpy as np

from trustchain.core.schemas import TrustState
from trustchain.probes.health import ProbeHealth
from trustchain.probes.scheduler import ProbeScheduler
from trustchain.runtime import System


def test_ticks_are_fixed_instants_and_not_repeated():
    s = ProbeScheduler(300.0, 4)
    assert s.ticks_until(0.0) == [0.0]
    assert s.ticks_until(100.0) == []
    assert s.ticks_until(1000.0) == [300.0, 600.0, 900.0]     # one case arrives after a quiet gap
    assert s.ticks_until(1000.0) == []


def test_long_idle_gap_is_capped():
    s = ProbeScheduler(10.0, 4, max_catchup=5)
    ticks = s.ticks_until(10_000.0)
    assert len(ticks) == 5 and ticks[-1] == 10_000.0


def test_old_probes_fade(registry):
    h = ProbeHealth(registry, half_life_s=600.0)
    for _ in range(200):
        h.record("device_risk", 1, True, ts=0.0)               # long good history
    for i in range(6):
        h.record("device_risk", 1, False, ts=10_000.0 + i)     # source breaks just now
    flat = ProbeHealth(registry)
    for _ in range(200):
        flat.record("device_risk", 1, True)
    for _ in range(6):
        flat.record("device_risk", 1, False)
    assert h.p_below_floor("device_risk", 10_010.0)["se_mean"] < flat.p_below_floor("device_risk")["se_mean"] - 0.2


def test_probes_run_without_any_decisions():
    s = System()
    flaky = lambda sid, truth, t: bool(truth) if sid != "device_risk" or t < 3000 else False  # noqa: E731
    s.run_probes(flaky, 12_000.0, np.random.default_rng(0))
    assert s.registry.trust["device_risk"] != TrustState.TRUSTED
    assert all(s.registry.trust[x] == TrustState.TRUSTED for x in s.registry.ids() if x != "device_risk")
    n = s.db.execute("SELECT COUNT(*) FROM probes").fetchone()[0]
    assert n == 41 * 4 * len(s.registry.ids())                  # rounds at 0,300,...,12000


def test_chain_stays_valid_when_timestamps_are_integers():
    s = System()                                   # interval_s is an int in the YAML
    s.run_probes(lambda sid, truth, t: bool(truth) if sid != "device_risk" else False, 6000.0, np.random.default_rng(1))
    s.chain.append("note", {"x": 1}, 5)            # an int timestamp must hash the same as it reads back
    assert s.chain.verify().ok
    assert any(e["kind"] == "breaker" for e in s.chain.entries())
