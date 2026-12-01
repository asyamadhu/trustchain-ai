"""Shared fixtures."""
import pytest

from trustchain.core.clock import SimClock
from trustchain.core.config import load_policy, load_sources
from trustchain.core.db import Database
from trustchain.core.registry import Registry
from trustchain.core.schemas import Case, Evidence


@pytest.fixture
def registry():
    return Registry(load_sources())


@pytest.fixture
def policy():
    return load_policy()


@pytest.fixture
def db():
    d = Database(":memory:")
    yield d
    d.close()


@pytest.fixture
def clock():
    return SimClock(100.0)


def make_case(cid="c1", amount=500.0, prior=0.02):
    return Case(case_id=cid, amount=amount, prior=prior, created_at=0.0)


def ev(source_id, fired, observed_at=95.0):
    return Evidence(source_id=source_id, fired=fired, observed_at=observed_at)
