"""Duplicating a source must not change the dependency-aware answer."""
from tests.conftest import ev, make_case
from trustchain.engine.decide import decide


def test_duplicated_lineage_does_not_inflate(registry, policy):
    base = decide(make_case(), [ev("geo_mismatch", True)], registry, policy, 100.0)
    both = decide(make_case(), [ev("geo_mismatch", True), ev("ip_reputation", True)], registry, policy, 100.0)
    # ip_reputation is stronger and shares lineage, so C uses it alone: it must equal ip_reputation alone
    only_ip = decide(make_case(), [ev("ip_reputation", True)], registry, policy, 100.0)
    assert both["methods"]["C"]["p"] == only_ip["methods"]["C"]["p"]
    assert both["methods"]["C"]["p"] >= base["methods"]["C"]["p"]
    assert both["methods"]["A"]["p"] > both["methods"]["C"]["p"]  # A double-counts, C does not


def test_repeated_same_source_is_superseded(registry, policy):
    p = decide(make_case(), [ev("device_risk", True, 90.0), ev("device_risk", True, 95.0)], registry, policy, 100.0)
    states = sorted((r["observed_at"], r["reason"]) for r in p["evidence"])
    assert states[0][1] == "superseded"
    single = decide(make_case(), [ev("device_risk", True, 95.0)], registry, policy, 100.0)
    assert p["p"] == single["p"]
