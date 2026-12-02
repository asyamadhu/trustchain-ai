import pytest

from tests.conftest import ev, make_case
from trustchain.core.errors import DuplicateCase
from trustchain.runtime import System


def test_replayed_case_id_is_refused_and_label_survives():
    s = System()
    s.decide_case(make_case("dup1", 500.0), [ev("consortium_alert", True)], 100.0)
    with pytest.raises(DuplicateCase):
        s.decide_case(make_case("dup1", 500.0), [ev("consortium_alert", False)], 101.0)
    assert s.ledger.get("dup1")["decided_at"] == 100.0
    assert s.db.execute("SELECT COUNT(*) FROM chain WHERE kind='decision'").fetchone()[0] == 1


def test_label_is_not_erased_by_a_replayed_decision():
    s = System()
    s.decide_case(make_case("dup2", 500.0), [], 100.0)          # ALLOW -> observable
    status, _ = s.submit_label("dup2", 1, "reviewer_pool", 200.0)
    assert status == "accepted"
    with pytest.raises(DuplicateCase):
        s.decide_case(make_case("dup2", 500.0), [], 300.0)
    row = s.ledger.get("dup2")
    assert row["label"] == 1 and row["state"] == "matured"


def test_spelling_variants_are_the_same_case():
    s = System()
    s.decide_case(make_case("Case-77"), [], 100.0)
    for variant in ("case-77", "  CASE-77 ", "ＣＡＳＥ-77"):          # case, padding, full-width letters
        with pytest.raises(DuplicateCase):
            s.decide_case(make_case(variant), [], 101.0)
    assert s.submit_label(" CASE-77", 1, "reviewer_pool", 200.0)[0] == "accepted"


def test_bad_case_ids_are_refused_not_repaired():
    for bad in ("", "   ", "a b", "a\nb", "a\x00b", "x" * 121):
        with pytest.raises(ValueError):
            make_case(bad)


def test_concurrent_submissions_yield_exactly_one_decision():
    import threading
    s = System()
    results, barrier = [], threading.Barrier(12)

    def go(i):
        barrier.wait()
        try:
            s.decide_case(make_case("race-1"), [ev("consortium_alert", i % 2 == 0)], 100.0 + i)
            results.append("ok")
        except DuplicateCase:
            results.append("dup")
        except Exception as e:  # noqa: BLE001 - any other type is a bug
            results.append(type(e).__name__)

    threads = [threading.Thread(target=go, args=(i,)) for i in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["dup"] * 11 + ["ok"]
    assert s.db.execute("SELECT COUNT(*) FROM chain WHERE kind='decision'").fetchone()[0] == 1
    assert s.chain.verify().ok


def test_integrity_error_from_another_process_becomes_duplicate_case(monkeypatch):
    s = System()
    s.decide_case(make_case("proc-1"), [], 100.0)
    monkeypatch.setattr(s.ledger, "get", lambda cid: None)     # simulate losing the race: the early checks see nothing
    with pytest.raises(DuplicateCase):
        s.decide_case(make_case("proc-1"), [], 101.0)
    assert s.db.execute("SELECT COUNT(*) FROM chain WHERE kind='decision'").fetchone()[0] == 1   # rolled back
    assert s.chain.verify().ok
