"""Whole loop on a clean simulated world: decide, record, label, learn, checkpoint, verify."""
import json

import pytest

from trustchain.audit.checkpoints import verify_against_chain
from trustchain.runtime import System
from trustchain.sim.runner import run_scenario
from trustchain.sim.scenarios import load_scenario
from trustchain.verifier.report import verify_package


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    d = tmp_path_factory.mktemp("sys")
    s = System(key_path=str(d / "key"), checkpoint_dir=str(d / "cp"), samples=100)
    sc = load_scenario("configs/scenarios/baseline_clean.yaml")
    sc.n_cases = 700
    res = run_scenario(sc, system=s)
    return s, res


def test_chain_valid_and_complete(run):
    s, res = run
    assert s.chain.verify().ok
    kinds = [e["kind"] for e in s.chain.entries()]
    assert kinds.count("decision") == 700
    assert kinds.count("outcome") > 600 and "learning" in kinds


def test_every_decision_package_verifies(run):
    s, _ = run
    bad = [pid for pid, p in s.packages.items() if not verify_package(json.loads(json.dumps(p)))["ok"]]
    assert bad == []


def test_chain_holds_the_same_packages(run):
    s, _ = run
    first = next(r for r in s.chain.entries() if r["kind"] == "decision")      # entry 1 is the initial snapshot
    e = json.loads(first["payload"])
    assert e["package"]["package_hash"] == s.packages[e["package"]["package_id"]]["package_hash"]


def test_blocked_cases_are_not_silently_negative(run):
    s, _ = run
    c = s.ledger.counts()
    assert c["unobservable"] > 0
    assert all(r["label"] is None for r in s.ledger.all() if r["state"] == "unobservable")


def test_learning_ran_and_snapshots_exist(run):
    s, _ = run
    assert s.snapshots.active_version() >= 1
    assert s.calibration["n"] > 0 and s.calibration["ece"] < 0.1


def test_checkpoint_then_tamper(run):
    s, _ = run
    cp = s.checkpoint(ts=1.0)
    assert verify_against_chain(cp, s.chain)[0]
    assert s.integrity()["chain_ok"]
    s.db.execute("UPDATE chain SET payload = replace(payload, '\"action\":\"ALLOW\"', '\"action\":\"HOLD\"') WHERE seq = 5")
    assert not s.integrity()["chain_ok"]
