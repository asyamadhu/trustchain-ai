import copy

import numpy as np

from tests.conftest import ev, make_case
from trustchain.audit.canonical import canonical_hash
from trustchain.engine.decide import decide
from trustchain.verifier.replay import replay

EVID = [ev("geo_mismatch", True), ev("consortium_alert", False), ev("device_risk", True)]


def make(registry, policy, method="C", samples=300):
    pol = policy.snapshot()
    pol["default_method"] = method
    from trustchain.core.schemas import Policy
    return decide(make_case(), EVID, registry, Policy(**pol), 100.0, samples=samples)


def rehash(p):
    p["package_hash"] = canonical_hash({k: v for k, v in p.items() if k != "package_hash"})
    return p


def failed(r):
    return {c["name"] for c in r["checks"] if not c["ok"]}


def test_honest_packages_pass_for_every_method(registry, policy):
    for m in ("A", "B", "C"):
        assert replay(make(registry, policy, m))["ok"], m


def test_forged_method_b_probability_with_valid_rehash_is_caught(registry, policy):
    p = copy.deepcopy(make(registry, policy, "B"))
    p["methods"]["B"]["p"] = 0.0005
    p["p"] = 0.0005                      # forger keeps the package self-consistent...
    rehash(p)                            # ...and fixes the hash
    assert "method_B_interval" in failed(replay(p))


def test_forged_interval_bounds_are_caught(registry, policy):
    p = copy.deepcopy(make(registry, policy, "C"))
    p["methods"]["C"]["hi"] = p["methods"]["C"]["hi"] * 0.5
    assert "method_C_interval" in failed(replay(rehash(p)))


def test_forged_sample_seed_or_count_is_caught(registry, policy):
    p = copy.deepcopy(make(registry, policy, "B"))
    p["methods"]["B"]["seed"] += 1       # a forger who picks a convenient stream...
    assert "method_B_interval" in failed(replay(rehash(p)))


def test_other_numpy_version_uses_a_monte_carlo_band(registry, policy):
    p = copy.deepcopy(make(registry, policy, "B"))
    p["methods"]["B"]["numpy"] = "0.0.0"
    assert replay(rehash(copy.deepcopy(p)))["ok"]          # honest value: well inside the band
    p["methods"]["B"]["p"] += 0.2
    p["p"] = p["methods"]["B"]["p"]
    assert "method_B_interval" in failed(replay(rehash(p)))


def test_package_without_sampling_fields_is_invalid_fail_closed(registry, policy):
    p = copy.deepcopy(make(registry, policy, "A"))
    for k in ("n_samples", "seed", "numpy"):
        p["methods"]["B"].pop(k)
        p["methods"]["C"].pop(k)
    r = replay(rehash(p))
    assert not r["ok"] and "method_B_interval" in failed(r)


def test_numpy_stream_is_deterministic_for_the_same_seed():
    a = np.random.default_rng(5).beta(2, 3, 5)
    b = np.random.default_rng(5).beta(2, 3, 5)
    assert (a == b).all()


def test_deleting_the_sampling_fields_does_not_bypass_the_check(registry, policy):
    p = copy.deepcopy(make(registry, policy, "B"))
    p["methods"]["B"]["p"] = 0.0005
    p["p"] = 0.0005
    for k in ("n_samples", "seed", "numpy"):
        p["methods"]["B"].pop(k)
    assert "method_B_interval" in failed(replay(rehash(p)))


def test_sample_count_is_bounded(registry, policy):
    for n in (1, 10**9, True, "300"):
        p = copy.deepcopy(make(registry, policy, "C"))
        p["methods"]["C"]["n_samples"] = n
        assert "method_C_interval" in failed(replay(rehash(p))), n
