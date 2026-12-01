"""Variants of the full system, each switching one idea off. Same simulated world for every variant."""
from __future__ import annotations

from trustchain.runtime import System
from trustchain.sim.runner import run_scenario
from trustchain.sim.scenarios import Scenario

VARIANTS = {
    "full":          dict(method="C", probes=True,  learning=True),
    "no_probes":     dict(method="C", probes=False, learning=True),
    "no_learning":   dict(method="C", probes=True,  learning=False),
    "independent_A": dict(method="A", probes=True,  learning=True),
}


def run_variant(sc: Scenario, variant: str, samples: int = 200) -> dict:
    v = VARIANTS[variant]
    system = System(samples=samples)
    system.policy.default_method = v["method"]
    res = run_scenario(sc, system=system, use_probes=v["probes"], use_learning=v["learning"])
    res["variant"] = variant
    return res
