"""Fast source health from probe results.

Probes are weighted by age: a probe observed `age` seconds ago counts 0.5 ** (age / half_life_s).
Old evidence therefore fades on its own, so a source that breaks is noticed after a few bad
rounds instead of after enough bad probes to outvote a long good history. Probes recorded
without a timestamp are undated and carry full weight (used by unit tests and imports).
"""
from __future__ import annotations

from collections import deque
from typing import Optional

from scipy.stats import beta as beta_dist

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

    def _w(self, ts: Optional[float], now: Optional[float]) -> float:
        if ts is None or now is None or not self.half_life_s:
            return 1.0
        return 0.5 ** (max(now - ts, 0.0) / self.half_life_s)

    def n_probes(self, source_id: str, now: Optional[float] = None) -> float:
        """Effective number of probes (age-weighted)."""
        return sum(self._w(t, now) for t, _ in self.pos[source_id]) + \
            sum(self._w(t, now) for t, _ in self.neg[source_id])

    def _posteriors(self, sid: str, now: Optional[float]):
        s = self.reg.specs[sid]
        k = self.prior_strength
        tp = sum(self._w(t, now) for t, f in self.pos[sid] if f)
        fn = sum(self._w(t, now) for t, f in self.pos[sid] if not f)
        tn = sum(self._w(t, now) for t, f in self.neg[sid] if not f)
        fp = sum(self._w(t, now) for t, f in self.neg[sid] if f)
        return (s.se * k + tp, (1 - s.se) * k + fn), (s.sp * k + tn, (1 - s.sp) * k + fp)

    def p_below_floor(self, sid: str, now: Optional[float] = None) -> dict:
        s = self.reg.specs[sid]
        (sa, sb), (pa, pb) = self._posteriors(sid, now)
        p_se = float(beta_dist.cdf(s.floor_se, sa, sb))
        p_sp = float(beta_dist.cdf(s.floor_sp, pa, pb))
        return {"p_se_below": p_se, "p_sp_below": p_sp, "p_any_below": 1 - (1 - p_se) * (1 - p_sp),
                "se_mean": sa / (sa + sb), "sp_mean": pa / (pa + pb), "n": self.n_probes(sid, now)}
