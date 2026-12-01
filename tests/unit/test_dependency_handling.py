from tests.conftest import ev, make_case
from trustchain.engine.decide import decide
from trustchain.evidence.dependency_graph import lineage_groups


def test_groups(registry):
    g = lineage_groups(["geo_mismatch", "ip_reputation", "device_risk"], registry)
    assert g["ipdata"] == ["geo_mismatch", "ip_reputation"]
    assert g["deviceintel"] == ["device_risk"]


def test_collapsed_member_marked_unused(registry, policy):
    p = decide(make_case(), [ev("geo_mismatch", True), ev("ip_reputation", True)], registry, policy, 100.0)
    by = {r["source_id"]: r for r in p["evidence"]}
    assert by["ip_reputation"]["state"] == "used"
    assert by["geo_mismatch"]["state"] == "fetched_unused"
    assert by["geo_mismatch"]["reason"] == "dependency_collapsed"
