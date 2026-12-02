"""Passive source health from delayed fraud labels: a second channel that a probe-aware source cannot game.

Probes ask a source questions it may recognise. Labels come from real cases the source cannot choose, so a source
that answers probes honestly but degrades on live traffic is exposed once its cases mature.

Two corrections make the evidence honest:
  * selective labels: each label is weighted by 1/propensity (capped), as in learning;
  * weighted counts overstate how much data there is, so the evidence is rescaled to Kish's effective sample size
    n_eff = (sum w)^2 / sum w^2 while keeping the weighted proportions.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from trustchain.core.registry import Registry
from trustchain.probes.health import ProbeHealth


class LabelHealth(ProbeHealth):
    def __init__(self, registry: Registry, window: int = 2000, prior_strength: float = 4.0,
                 half_life_s: Optional[float] = 86400.0, weight_cap: float = 10.0):
        super().__init__(registry, window=window, prior_strength=prior_strength, half_life_s=half_life_s)
        self.weight_cap = weight_cap

    def record_label(self, sid: str, truth: int, fired: bool, ts: float, weight: float = 1.0) -> None:
        w = min(max(float(weight), 0.0), self.weight_cap)
        if w <= 0:
            return
        (self.pos if truth == 1 else self.neg)[sid].append((ts, bool(fired), w))

    def _sums(self, d, now: Optional[float]) -> tuple[float, float]:
        if not d:
            return 0.0, 0.0
        ts = np.array([t for t, *_ in d], dtype=float)
        fired = np.array([f for _, f, *_ in d], dtype=bool)
        wi = np.array([(x[2] if len(x) > 2 else 1.0) for x in d], dtype=float)
        decay = 1.0 if not self.half_life_s or now is None else 0.5 ** (np.maximum(now - ts, 0.0) / self.half_life_s)
        w = wi * decay
        tot = float(w.sum())
        if tot <= 0:
            return 0.0, 0.0
        n_eff = tot * tot / float((w * w).sum())            # Kish effective sample size
        share = float(w[fired].sum()) / tot
        return n_eff * share, n_eff * (1.0 - share)
