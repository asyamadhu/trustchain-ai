import json

import numpy as np

from trustchain.core.config import load_default
from trustchain.core.schemas import SourceParams
from trustchain.learning.source_health import learn
from trustchain.learning.update_gate import evaluate_gate

CFG = load_default()


def make_rows(registry, n, se_true, sp_true, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        y = int(rng.random() < 0.3)
        fired = bool(rng.random() < (se_true if y else 1 - sp_true))
        rows.append({"case_id": f"c{i}", "label": y, "propensity": 1.0, "p": 0.3, "amount": 400.0,
                     "decided_at": float(i), "action": "ALLOW",
                     "signals": json.dumps({"prior": 0.3, "fired": {"device_risk": fired}})})
    return rows


def test_good_update_accepted(registry, policy):
    """Reality: device_risk is somewhat weaker than its prior claims. Learning that should pass the gate."""
    reg = registry.copy()
    reg.params["device_risk"] = SourceParams(se_a=0.80 * 60, se_b=0.20 * 60, sp_a=0.9 * 60, sp_b=0.1 * 60)
    rows = make_rows(reg, 1200, se_true=0.68, sp_true=0.9)
    cand, _ = learn(reg, rows[:800])
    res = evaluate_gate(reg, cand, rows[800:], policy, CFG)
    assert res.accepted, res.reasons


def test_poisoned_update_rejected(registry, policy):
    rows = make_rows(registry, 300, se_true=0.7, sp_true=0.9)
    bad = {k: v.model_copy() for k, v in registry.params.items()}
    bad["device_risk"] = SourceParams(se_a=1.0, se_b=99.0, sp_a=1.0, sp_b=99.0)  # absurd
    res = evaluate_gate(registry, bad, rows, policy, CFG)
    assert not res.accepted
    assert any("update_validation" in r or "regressed" in r for r in res.reasons)


def test_too_little_data_rejected(registry, policy):
    res = evaluate_gate(registry, dict(registry.params), make_rows(registry, 5, 0.7, 0.9), policy, CFG)
    assert not res.accepted and any("insufficient" in r for r in res.reasons)


def test_large_jumps_are_refused_even_if_they_look_good(registry, policy):
    """Abrupt change is the breaker's job (fast, probe-based); the slow learner only takes bounded steps."""
    reg = registry.copy()
    reg.params["device_risk"] = SourceParams(se_a=0.95 * 60, se_b=0.05 * 60, sp_a=0.9 * 60, sp_b=0.1 * 60)
    rows = make_rows(reg, 600, se_true=0.55, sp_true=0.9)
    cand, _ = learn(reg, rows[:400])
    res = evaluate_gate(reg, cand, rows[400:], policy, CFG)
    assert not res.accepted and any("se_jump" in r for r in res.reasons)
