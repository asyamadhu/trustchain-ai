"""Ablation, omission and attribution must reason about the action that was actually taken (guard included)."""
import itertools
import random

from tests.conftest import ev, make_case
from trustchain.core.schemas import Policy
from trustchain.engine.decide import decide
from trustchain.attribution.interventions import outcome_after
from trustchain.verifier.ablation import ablate
from trustchain.verifier.omission import audit_omissions


def guarded_policy(policy):
    d = policy.snapshot()
    d["conflict_guard"] = {"threshold": 0.5, "min_weight": 1.0, "min_action": "STEP_UP"}
    return Policy(**d)


def combos(registry):
    ids = registry.ids()
    rng = random.Random(3)
    out = []
    for k in (2, 3):
        for sub in itertools.combinations(ids, k):
            if len({registry.specs[s].lineage for s in sub}) == k:          # distinct lineages only
                out.append([(s, rng.random() < 0.5) for s in sub])
    return out


def test_no_op_intervention_reproduces_the_guarded_decision(registry, policy):
    pol = guarded_policy(policy)
    hit = 0
    for c in combos(registry):
        p = decide(make_case(), [ev(s, f) for s, f in c], registry, pol, 100.0, samples=100)
        assert outcome_after(p, pol, (), None)["action"] == p["action"]
        hit += p["guard"]["triggered"]
    assert hit > 0, "test needs at least one case where the guard actually fires"


def test_ablation_matches_a_fresh_guarded_decision(registry, policy):
    pol = guarded_policy(policy)
    for c in combos(registry):
        p = decide(make_case(), [ev(s, f) for s, f in c], registry, pol, 100.0, samples=100)
        for row in ablate(p)["rows"]:
            rest = [(s, f) for s, f in c if s != row["removed"]]
            q = decide(make_case(), [ev(s, f) for s, f in rest], registry, pol, 100.0, samples=100)
            assert row["action_without"] == q["action"], (c, row)


def test_omission_audit_is_guard_aware(registry, policy):
    pol = guarded_policy(policy)
    p = decide(make_case(), [ev("geo_mismatch", True), ev("consortium_alert", False)], registry, pol, 100.0, samples=100)
    assert p["guard"]["triggered"]
    for r in audit_omissions(p)["rows"]:
        if "outcomes" in r:
            sid = r["source_id"]
            for fired, key in ((True, "if_fired"), (False, "if_quiet")):
                q = decide(make_case(), [ev("geo_mismatch", True), ev("consortium_alert", False), ev(sid, fired)],
                           registry, pol, 100.0, samples=100)
                if not any(e["source_id"] == sid and e["state"] == "used" for e in q["evidence"]):
                    continue                                                  # collapsed away in the engine
                assert r["outcomes"][key] == q["action"], (sid, key)
