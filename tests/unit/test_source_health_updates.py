import json

import pytest

from trustchain.learning.source_health import learn, update_params


def row(fired, label, prop=1.0, sid="device_risk"):
    return {"label": label, "propensity": prop, "signals": json.dumps({"fired": {sid: fired}})}


def test_update_directions(registry):
    p0 = registry.params["device_risk"]
    assert update_params(p0, True, 1).se_a == p0.se_a + 1       # caught fraud
    assert update_params(p0, False, 1).se_b == p0.se_b + 1      # missed fraud
    assert update_params(p0, False, 0).sp_a == p0.sp_a + 1      # correct quiet
    assert update_params(p0, True, 0).sp_b == p0.sp_b + 1       # false alarm


def test_learning_moves_toward_truth_and_skips_unknowns(registry):
    rows = [row(False, 1) for _ in range(100)] + [row(True, 0, prop=0.0)] + [row(True, None)]
    new, stats = learn(registry, rows)
    assert new["device_risk"].se_mean < registry.params["device_risk"].se_mean - 0.2
    assert stats == {"used": 100, "skipped_no_label": 1, "skipped_not_estimable": 1}
    assert registry.params["device_risk"].se_a == pytest.approx(0.7 * 60)    # original untouched


def test_inverse_propensity_weighting(registry):
    a, _ = learn(registry, [row(False, 1, prop=1.0)])
    b, _ = learn(registry, [row(False, 1, prop=0.1)])
    assert b["device_risk"].se_b - registry.params["device_risk"].se_b == pytest.approx(10.0)
    assert a["device_risk"].se_b - registry.params["device_risk"].se_b == pytest.approx(1.0)
