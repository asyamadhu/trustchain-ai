"""Fast source health from probe results.

Probes are weighted by age: a probe observed `age` seconds ago counts 0.5 ** (age / half_life_s).
Old evidence therefore fades on its own, so a source that breaks is noticed after a few bad
rounds instead of after enough bad probes to outvote a long good history. Probes recorded
without a timestamp are undated and carry full weight (used by unit tests and imports).
"""
from __future__ import annotations

from collections import deque
from typing import Optional

import numpy as np
from scipy.special import betainc

from trustchain.core.registry import Registry


class ProbeHealth:
    def __init__(self, registry: Registry, window: int = 400, prior_strength: float = 4.0,
                 half_life_s: Optional[float] = None):
        self.reg = registry
        self.window = window                      # memory bound only; decay does the forgetting
        self.prior_strength = prior_strength
        self.half_life_s = half_life_s
        # entries are (timestamp or None, fired)
        self.pos: dict[str, deque] = {s: deque(maxlen=window) for s in registry.ids()}  # truth=1
        self.neg: dict[str, deque] = {s: deque(maxlen=window) for s in registry.ids()}  # truth=0

    def record(self, source_id: str, truth: int, fired: bool, ts: Optional[float] = None) -> None:
        (self.pos if truth == 1 else self.neg)[source_id].append((ts, bool(fired)))

    def reset(self, source_id: str) -> None:
        self.pos[source_id].clear()
        self.neg[source_id].clear()

    def _prune(self, d: deque, now: Optional[float]) -> None:
        """Drop probes older than 10 half-lives: their weight is below 0.1% and they only cost time."""
        if not self.half_life_s or now is None:
            return
        horizon = now - 10.0 * self.half_life_s
        while d and d[0][0] is not None and d[0][0] < horizon:
            d.popleft()

    def _sums(self, d: deque, now: Optional[float]) -> tuple[float, float]:
        """(weight of probes that fired, weight of probes that did not)."""
        if not d:
            return 0.0, 0.0
        ts = np.array([np.nan if t is None else t for t, _ in d], dtype=float)
        fired = np.array([f for _, f in d], dtype=bool)
        if not self.half_life_s or now is None:
            w = np.ones(len(d))
        else:
            w = np.where(np.isnan(ts), 1.0, 0.5 ** (np.maximum(now - ts, 0.0) / self.half_life_s))
        return float(w[fired].sum()), float(w[~fired].sum())

    def _counts(self, sid: str, now: Optional[float]):
        self._prune(self.pos[sid], now)
        self._prune(self.neg[sid], now)
        tp, fn = self._sums(self.pos[sid], now)
        fp, tn = self._sums(self.neg[sid], now)
        return tp, fn, tn, fp

    def n_probes(self, source_id: str, now: Optional[float] = None) -> float:
        """Effective number of probes (age-weighted)."""
        return float(sum(self._counts(source_id, now)))

    def _posteriors(self, sid: str, now: Optional[float]):
        s = self.reg.specs[sid]
        k = self.prior_strength
        tp, fn, tn, fp = self._counts(sid, now)
        return (s.se * k + tp, (1 - s.se) * k + fn), (s.sp * k + tn, (1 - s.sp) * k + fp)

    def p_below_floor(self, sid: str, now: Optional[float] = None) -> dict:
        s = self.reg.specs[sid]
        (sa, sb), (pa, pb) = self._posteriors(sid, now)
        p_se = float(betainc(sa, sb, s.floor_se))
        p_sp = float(betainc(pa, pb, s.floor_sp))
        return {"p_se_below": p_se, "p_sp_below": p_sp, "p_any_below": 1 - (1 - p_se) * (1 - p_sp),
                "se_mean": sa / (sa + sb), "sp_mean": pa / (pa + pb), "n": float(sum(self._counts(sid, now)))}
