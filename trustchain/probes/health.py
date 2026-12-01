"""Fast source health from probe results (a sliding window, independent of slow labels)."""
from __future__ import annotations

from collections import deque

from scipy.stats import beta as beta_dist

from trustchain.core.registry import Registry


class ProbeHealth:
    def __init__(self, registry: Registry, window: int = 40, prior_strength: float = 4.0):
        self.reg = registry
        self.window = window
        self.prior_strength = prior_strength
        self.pos: dict[str, deque] = {s: deque(maxlen=window) for s in registry.ids()}  # truth=1 -> fired?
        self.neg: dict[str, deque] = {s: deque(maxlen=window) for s in registry.ids()}  # truth=0 -> fired?

    def record(self, source_id: str, truth: int, fired: bool) -> None:
        (self.pos if truth == 1 else self.neg)[source_id].append(bool(fired))

    def reset(self, source_id: str) -> None:
        self.pos[source_id].clear()
        self.neg[source_id].clear()

    def n_probes(self, source_id: str) -> int:
        return len(self.pos[source_id]) + len(self.neg[source_id])

    def _posteriors(self, sid: str):
        s = self.reg.specs[sid]
        k = self.prior_strength
        tp = sum(self.pos[sid])
        fn = len(self.pos[sid]) - tp
        tn = sum(1 for f in self.neg[sid] if not f)
        fp = len(self.neg[sid]) - tn
        return (s.se * k + tp, (1 - s.se) * k + fn), (s.sp * k + tn, (1 - s.sp) * k + fp)

    def p_below_floor(self, sid: str) -> dict:
        s = self.reg.specs[sid]
        (sa, sb), (pa, pb) = self._posteriors(sid)
        p_se = float(beta_dist.cdf(s.floor_se, sa, sb))
        p_sp = float(beta_dist.cdf(s.floor_sp, pa, pb))
        return {"p_se_below": p_se, "p_sp_below": p_sp, "p_any_below": 1 - (1 - p_se) * (1 - p_sp),
                "se_mean": sa / (sa + sb), "sp_mean": pa / (pa + pb), "n": self.n_probes(sid)}
