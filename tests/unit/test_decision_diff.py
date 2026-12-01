import json

from trustchain.core.schemas import SourceParams
from trustchain.learning.decision_diff import decision_diff, with_params


def rows(n=40):
    out = []
    for i in range(n):
        label = 1 if i % 4 == 0 else 0
        out.append({"case_id": f"c{i}", "label": label if i % 5 else None, "propensity": 1.0 if i % 7 else 0.0,
                    "amount": 500.0, "decided_at": 100.0 + i, "p": 0.2, "action": "ALLOW",
                    "signals": json.dumps({"prior": 0.05, "fired": {"consortium_alert": i % 4 == 0}})})
    return out


def test_identical_params_have_no_flips(registry, policy):
    d = decision_diff(rows(), registry, registry, policy)
    assert d["flips"] == 0 and d["exact_cost_delta_on_revealed"] == 0


def test_candidate_that_distrusts_a_good_source_is_costlier(registry, policy):
    bad = {k: v.model_copy() for k, v in registry.params.items()}
    bad["consortium_alert"] = SourceParams(se_a=5.0, se_b=45.0, sp_a=25.0, sp_b=25.0)  # now useless
    d = decision_diff(rows(), registry, with_params(registry, bad), policy)
    assert d["flips"] > 0
    assert d["exact_cost_delta_on_revealed"] > 0          # candidate misses real fraud
    assert d["unknown_label_flips"] > 0                   # unrevealed flips are counted separately
    assert d["not_estimable_cases"] > 0                   # zero-propensity cases are flagged, not weighted
