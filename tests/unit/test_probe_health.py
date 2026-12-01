from trustchain.probes.health import ProbeHealth


def feed(h, sid, se, sp, n=20):
    for i in range(n):
        h.record(sid, 1, i < se * n)
        h.record(sid, 0, i >= sp * n)   # fired (false positive) when i >= sp*n


def test_healthy_source_not_flagged(registry):
    h = ProbeHealth(registry)
    feed(h, "device_risk", 0.7, 0.9, 40)
    assert h.p_below_floor("device_risk")["p_any_below"] < 0.05


def test_degraded_source_flagged(registry):
    h = ProbeHealth(registry)
    feed(h, "device_risk", 0.15, 0.9)    # Se collapses
    r = h.p_below_floor("device_risk")
    assert r["p_se_below"] > 0.95 and r["p_any_below"] > 0.95


def test_few_probes_are_not_conclusive(registry):
    h = ProbeHealth(registry)
    h.record("device_risk", 1, False)
    assert h.p_below_floor("device_risk")["p_any_below"] < 0.5
