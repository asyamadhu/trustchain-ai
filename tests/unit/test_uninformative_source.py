from tests.conftest import ev, make_case
from trustchain.core.config import load_sources
from trustchain.core.registry import Registry
from trustchain.engine.decide import decide


def test_uninformative_source_changes_nothing(policy):
    specs = load_sources()
    specs[0].se, specs[0].sp = 0.3, 0.7
    reg = Registry(specs)
    sid = specs[0].id
    p = decide(make_case(), [ev(sid, True)], reg, policy, 100.0)
    assert abs(p["p"] - 0.02) < 1e-9
    rec = p["evidence"][0]
    assert rec["state"] == "fetched_unused" and rec["reason"] == "uninformative"
