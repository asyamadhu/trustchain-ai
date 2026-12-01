"""Planted faults are detected within hours, and healthy sources are not blamed."""

from trustchain.runtime import System
from trustchain.sim.runner import run_scenario
from trustchain.sim.scenarios import load_scenario

D = 86400.0


def run(name, n=1500, seed=101, **kw):
    sc = load_scenario(f"configs/scenarios/{name}.yaml")
    sc.n_cases, sc.seed = n, seed
    return sc, run_scenario(sc, system=System(samples=100), use_learning=False, **kw)


def quarantines(res):
    return [e for e in res["system"].breaker.events if e["to"] == "quarantined"]


def test_clean_world_has_no_false_quarantines():
    for seed in (1, 2, 3):
        _, res = run("baseline_clean", seed=seed)
        assert quarantines(res) == []


def test_silent_failure_detected_quickly_and_only_the_right_source():
    sc, res = run("silent_wrong")
    q = quarantines(res)
    assert q and {e["source_id"] for e in q} == {"device_risk"}
    delay = q[0]["t"] - 4 * D
    assert 0 <= delay < 0.5 * D                      # under 12 simulated hours
    restored = [e for e in res["system"].breaker.events if e["to"] == "trusted"]
    assert restored and restored[-1]["t"] > 8 * D    # only after the fault actually ended


def test_shared_upstream_shift_quarantines_the_affected_lineage():
    _, res = run("shared_upstream")
    assert {e["source_id"] for e in quarantines(res)} <= {"geo_mismatch", "ip_reputation"}
    assert quarantines(res)


def test_stale_data_is_rejected_by_the_engine_not_trusted():
    sc, res = run("stale_source")
    s = res["system"]
    stale = [p for p in s.packages.values() for r in p["evidence"]
             if r["source_id"] == "velocity_graph" and r["reason"] == "stale"]
    assert len(stale) > 20
    assert all(r["state"] == "fetched_rejected" for p in s.packages.values() for r in p["evidence"] if r["reason"] == "stale")


def test_label_flood_is_capped():
    sc, res = run("feedback_burst", n=2000)
    rows = res["system"].db.query("SELECT reason, COUNT(*) n FROM feedback WHERE reviewer='mallory' GROUP BY reason")
    by = {r["reason"]: r["n"] for r in rows}
    assert by.get("burst_quarantine", 0) > 0
    assert sum(1 for _ in res["system"].db.query("SELECT 1 FROM feedback WHERE reviewer='mallory' AND status='accepted'")) <= 50


def test_two_simultaneous_failures_are_both_caught():
    _, res = run("interacting_failure")
    assert {e["source_id"] for e in quarantines(res)} >= {"device_risk", "consortium_alert"}
