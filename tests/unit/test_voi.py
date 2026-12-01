import pytest

from trustchain.engine.voi import value_of_information


def test_voi_positive_near_threshold(policy):
    v = value_of_information(0.3, 500.0, 0.85, 0.97, 0.01, policy)
    assert v["gross"] > 0 and v["fetch"]


def test_voi_zero_when_decision_cannot_change(policy):
    v = value_of_information(0.0001, 10.0, 0.6, 0.8, 0.0, policy)
    assert v["gross"] == pytest.approx(0.0, abs=1e-9)


def test_expensive_source_not_fetched(policy):
    v = value_of_information(0.3, 500.0, 0.85, 0.97, 1e6, policy)
    assert not v["fetch"]
