"""The self-confirming loop: blocked cases hide their labels, so naive learning under-rates strong sources.

Audit sampling with a positive propensity everywhere plus inverse-propensity weighting recovers most of it.
"""
import statistics as st

from experiments.metrics import estimate_se
from trustchain.runtime import System
from trustchain.sim.runner import run_scenario
from trustchain.sim.scenarios import load_scenario

TRUE_SE = 0.85  # consortium_alert


def estimates(floor_rate, weighted):
    out = []
    for seed in (1, 2, 3, 4):
        sc = load_scenario("configs/scenarios/baseline_clean.yaml")
        sc.n_cases, sc.seed = 4000, seed
        s = System(samples=100)
        s.cfg["audit"]["floor_rate"] = floor_rate
        run_scenario(sc, system=s, use_learning=False, use_probes=False)
        out.append(estimate_se(s.ledger.matured(), "consortium_alert", weighted)["se_hat"])
    return st.mean(out)


def test_naive_learning_is_badly_biased_and_audit_ipw_recovers():
    naive = estimates(0.0, weighted=False)
    corrected = estimates(0.10, weighted=True)
    assert naive < 0.55                                   # strong source looks weak: the loop confirms itself
    assert abs(corrected - TRUE_SE) < 0.12
    assert abs(corrected - TRUE_SE) < abs(naive - TRUE_SE) / 2
