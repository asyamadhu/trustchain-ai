"""Known-answer probes on their own clock.

Probe rounds fire at fixed instants k * interval_s. They do not wait for a decision to arrive:
`ticks_until(now)` returns every round that has come due, each at its own timestamp, so quiet
traffic cannot delay detection and a burst of traffic cannot speed it up.
"""
from __future__ import annotations

import numpy as np


class ProbeScheduler:
    def __init__(self, interval_s: float, per_source: int, max_catchup: int = 200):
        self.interval_s = interval_s
        self.per_source = per_source
        self.max_catchup = max_catchup
        self.next_k = 0                      # index of the next round that has not run yet

    def ticks_until(self, now: float) -> list[float]:
        """Round timestamps in (already-run, now]. If the system was idle for a very long time only
        the most recent `max_catchup` rounds run (older rounds would be stale anyway)."""
        last_k = int(now // self.interval_s)
        if last_k < self.next_k:
            return []
        first_k = max(self.next_k, last_k - self.max_catchup + 1)
        self.next_k = last_k + 1
        return [float(k * self.interval_s) for k in range(first_k, last_k + 1)]

    def plan(self, source_ids: list[str], rng: np.random.Generator) -> list[tuple[str, int]]:
        """Balanced probes: half known-fraud, half known-legit, so Se and Sp are both measured."""
        out = []
        for sid in source_ids:
            truths = [1] * (self.per_source // 2 + self.per_source % 2) + [0] * (self.per_source // 2)
            rng.shuffle(truths)
            out.extend((sid, int(t)) for t in truths)
        return out
