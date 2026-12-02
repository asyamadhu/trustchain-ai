"""Documents a KNOWN LIMIT: probes cannot catch a source that recognises them and answers honestly.
If this test ever fails on the 'fully aware' half, a defence was added: update docs/claims.md."""
from experiments.ablations import run_variant
from trustchain.core.config import ROOT
from trustchain.sim.scenarios import load_scenario


def _quarantined(name):
    sc = load_scenario(ROOT / "configs/scenarios" / f"{name}.yaml")
    sc.n_cases, sc.seed = 700, 101
    res = run_variant(sc, "full")
    return any(e["source_id"] == "device_risk" and e["to"] == "quarantined" for e in res["system"].breaker.events)


def test_probes_catch_naive_fault():
    assert _quarantined("silent_wrong")


def test_probe_aware_adversary_is_not_caught_by_probes_alone():
    assert not _quarantined("probe_aware_10")
