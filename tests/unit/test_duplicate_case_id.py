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
