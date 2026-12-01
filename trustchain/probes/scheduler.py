"""Known-answer probes: synthetic cases with a known truth, sent to every source on a schedule."""
from __future__ import annotations

import numpy as np


class ProbeScheduler:
    def __init__(self, interval_s: float, per_source: int):
        self.interval_s = interval_s
        self.per_source = per_source
        self.last_run = -float("inf")

    def due(self, now: float) -> bool:
        return now - self.last_run >= self.interval_s

    def plan(self, source_ids: list[str], now: float, rng: np.random.Generator) -> list[tuple[str, int]]:
        """Balanced probes: half known-fraud, half known-legit, so Se and Sp are both measured."""
        self.last_run = now
        out = []
        for sid in source_ids:
            truths = [1] * (self.per_source // 2 + self.per_source % 2) + [0] * (self.per_source // 2)
            rng.shuffle(truths)
            out.extend((sid, int(t)) for t in truths)
        return out
