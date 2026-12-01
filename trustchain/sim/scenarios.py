"""Scenario definitions loaded from configs/scenarios/*.yaml."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from trustchain.core.config import load_yaml
from trustchain.sim.faults import Fault, from_dict


@dataclass
class Scenario:
    name: str
    description: str
    n_cases: int
    duration_s: float
    base_rate: float
    seed: int
    rho: float
    faults: list[Fault] = field(default_factory=list)
    label_overrides: dict = field(default_factory=dict)
    feedback_attack: dict = field(default_factory=dict)


def load_scenario(path: str | Path) -> Scenario:
    d = load_yaml(path)
    return Scenario(
        name=d["name"], description=d.get("description", ""), n_cases=int(d["n_cases"]),
        duration_s=float(d["duration_s"]), base_rate=float(d.get("base_rate", 0.04)),
        seed=int(d.get("seed", 1)), rho=float(d.get("rho", 0.85)),
        faults=[from_dict(f) for f in d.get("faults", [])],
        label_overrides=d.get("labels", {}), feedback_attack=d.get("feedback_attack", {}),
    )
