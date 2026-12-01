import pytest

from trustchain.core.config import load_default
from trustchain.ledger.outcomes import OutcomeLedger

CFG = load_default()


def led(db):
    return OutcomeLedger(db, CFG)


def test_states(db):
    L = led(db)
    assert L.record_decision("a", "ALLOW", 0.01, 100, 0, "slow", 1.0, False) == "pending"
    assert L.record_decision("b", "HOLD", 0.9, 100, 0, "slow", 0.0, False) == "unobservable"
    assert L.record_decision("c", "HOLD", 0.3, 100, 0, "slow", 0.1, True) == "pending"
    assert L.record_decision("d", "HOLD", 0.3, 100, 0, "slow", 0.1, False) == "unobservable"
    assert L.counts() == {"pending": 2, "matured": 0, "unobservable": 2}


def test_unknown_is_not_negative(db):
    L = led(db)
    L.record_decision("a", "ALLOW", 0.01, 100, 0, "slow", 1.0, False)
    assert L.get("a")["label"] is None
    assert L.matured() == []


def test_transitions(db):
    L = led(db)
    L.record_decision("a", "ALLOW", 0.01, 100, 0, "fast", 1.0, False)
    L.record_decision("b", "HOLD", 0.9, 100, 0, "fast", 0.0, False)
    assert L.record_outcome("a", 1, 50.0) == "matured"
    assert L.record_outcome("a", 1, 60.0) == "matured"   # idempotent
    with pytest.raises(ValueError):
        L.record_outcome("a", 0, 60.0)                  # cannot flip a matured label
    with pytest.raises(ValueError):
        L.record_outcome("b", 1, 60.0)                  # unobservable cannot be labelled
    with pytest.raises(KeyError):
        L.record_outcome("zz", 1, 60.0)
