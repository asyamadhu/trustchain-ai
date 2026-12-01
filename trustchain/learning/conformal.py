"""Adaptive conformal calibration (Gibbs & Candes style) of the probability estimate.

Claim is limited to the eligible population: matured cases whose label could be observed.
"""
from __future__ import annotations

import math


class AdaptiveConformal:
    def __init__(self, alpha: float = 0.1, gamma: float = 0.02, warmup: int = 20):
        self.target = alpha
        self.alpha_t = alpha
        self.gamma = gamma
        self.warmup = warmup
        self.scores: list[float] = []
        self.hits: list[int] = []

    def _quantile(self) -> float:
        if not self.scores:
            return 1.0
        if self.alpha_t <= 0:
            return 1.0
        if self.alpha_t >= 1:
            return 0.0
        s = sorted(self.scores)
        k = min(len(s) - 1, math.ceil((1 - self.alpha_t) * (len(s) + 1)) - 1)
        return s[max(k, 0)]

    def interval(self, p: float) -> tuple[float, float]:
        q = self._quantile()
        return max(p - q, 0.0), min(p + q, 1.0)

    def update(self, p: float, y: int) -> None:
        """Observe an outcome. Counts a miss when |y - p| exceeds the current quantile."""
        score = abs(y - p)
        if len(self.scores) >= self.warmup:
            miss = int(score > self._quantile())
            self.hits.append(1 - miss)
            self.alpha_t += self.gamma * (self.target - miss)
        self.scores.append(score)

    @property
    def coverage(self) -> float:
        return sum(self.hits) / len(self.hits) if self.hits else float("nan")
