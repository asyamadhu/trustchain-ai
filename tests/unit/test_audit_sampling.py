import pytest

from trustchain.core.config import load_default
from trustchain.ledger.audit_sampling import audit_decision
from trustchain.ledger.propensity import ipw_weight, observation_propensity

CFG = load_default()["audit"]


def test_propensities():
    assert observation_propensity("ALLOW", 0.01, CFG) == 1.0
    assert observation_propensity("HOLD", 0.3, CFG) == CFG["rate"]
    assert observation_propensity("HOLD", 0.99, CFG) == CFG["floor_rate"]   # outside band: small but positive
    assert observation_propensity("HOLD", 0.99, dict(CFG, floor_rate=0.0)) == 0.0
    assert ipw_weight(0.0) is None                              # not estimable, never infinity
    assert ipw_weight(0.1) == pytest.approx(10.0)


def test_audit_rate_close_to_target_and_deterministic():
    n = 20000
    hits = sum(audit_decision(f"c{i}", "HOLD", 0.3, CFG, 1)[0] for i in range(n))
    assert abs(hits / n - CFG["rate"]) < 0.01
    assert audit_decision("x", "HOLD", 0.3, CFG, 1) == audit_decision("x", "HOLD", 0.3, CFG, 1)
    hi = sum(audit_decision(f"c{i}", "HOLD", 0.99, CFG, 1)[0] for i in range(n))
    assert abs(hi / n - CFG["floor_rate"]) < 0.01
    assert not any(audit_decision(f"c{i}", "HOLD", 0.99, dict(CFG, floor_rate=0.0), 1)[0] for i in range(500))
    assert not any(audit_decision(f"c{i}", "ALLOW", 0.5, CFG, 1)[0] for i in range(500))   # allowed cases need no audit
