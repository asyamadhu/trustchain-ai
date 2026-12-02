from tests.conftest import ev, make_case
from trustchain.runtime import System
from trustchain.verifier.mutation import mutation_report


def test_every_verified_field_mutant_is_caught_and_swaps_need_the_chain():
    s = System(samples=200)
    pk = [s.decide_case(make_case(f"mu{i}", 1000.0 + 700 * i),
                        [ev("consortium_alert", i % 2 == 0), ev("geo_mismatch", i % 3 == 0)], 100.0 + i) for i in range(6)]
    rep = mutation_report(pk, s)
    g = rep["groups"]
    assert g["verified"]["applied"] > 60
    assert g["verified"]["survived"] == 0, [r for r in rep["rows"] if r["group"] == "verified" and r["survived"]]
    assert g["verified"]["caught_by_replay"] == g["verified"]["applied"]
    # Display fields are not recomputed (documented blind spot), but they cannot be altered after issue either:
    assert g["display"]["caught_by_replay"] == 0 and g["display"]["caught_by_anchors"] == g["display"]["applied"] > 0
    assert g["coordinated"]["caught_by_replay"] == 0 and g["coordinated"]["caught_by_anchors"] == g["coordinated"]["applied"] > 0
