from trustchain.core.config import load_default
from trustchain.ledger.label_validation import LabelValidator
from trustchain.ledger.outcomes import OutcomeLedger

CFG = load_default()


def setup(db):
    L = OutcomeLedger(db, CFG)
    L.record_decision("a", "ALLOW", 0.01, 100, 10.0, "fast", 1.0, False)
    L.record_decision("h", "HOLD", 0.9, 100, 10.0, "fast", 0.0, False)
    return L, LabelValidator(db, L, CFG)


def test_rules(db):
    L, V = setup(db)
    assert V.submit("zz", 1, "r", 20.0) == ("rejected", "unknown_case")
    assert V.submit("a", 2, "r", 20.0) == ("rejected", "invalid_label")
    assert V.submit("a", 1, "r", 5.0) == ("rejected", "label_before_decision")
    assert V.submit("h", 1, "r", 20.0) == ("rejected", "unobservable_case")
    assert V.submit("a", 1, "r", 20.0)[0] == "accepted"
    assert V.submit("a", 1, "r2", 21.0)[0] == "duplicate"
    assert V.submit("a", 0, "r2", 22.0) == ("rejected", "conflicting_relabel")
    assert L.get("a")["label"] == 1


def test_burst_is_quarantined(db):
    L = OutcomeLedger(db, CFG)
    V = LabelValidator(db, L, CFG)
    for i in range(60):
        L.record_decision(f"c{i}", "ALLOW", 0.01, 10, 0.0, "fast", 1.0, False)
    res = [V.submit(f"c{i}", 1, "mallory", 100.0 + i)[1] for i in range(60)]
    assert res.count("burst_quarantine") == 60 - CFG["labels"]["burst_max_per_reviewer"]
