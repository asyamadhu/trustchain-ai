"""When does the truth arrive? Fast disputes versus slow chargebacks."""
from __future__ import annotations

import numpy as np


def pick_stream(rng: np.random.Generator, fast_share: float = 0.3) -> str:
    return "fast" if rng.random() < fast_share else "slow"


def label_arrival(truth: int, stream: str, decided_at: float, cfg_labels: dict, rng: np.random.Generator) -> float:
    fast_h, slow_h = cfg_labels["fast_horizon_s"], cfg_labels["slow_horizon_s"]
    if stream == "fast":
        delay = min(float(rng.exponential(fast_h / 4)), fast_h) if truth else fast_h
    else:
        delay = float(rng.uniform(0.5, 1.0) * slow_h) if truth else slow_h
    return decided_at + delay
