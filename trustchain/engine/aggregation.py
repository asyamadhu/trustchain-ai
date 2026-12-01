"""Evidence aggregation.

A  independent: every informative item counts, point estimates.
B  reliability-aware: as A, but Se/Sp are uncertain (Beta posteriors) -> an interval.
C  dependency-aware: as B, but items sharing a lineage count once (the strongest member).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

EPS = 1e-6


def clip(x: float) -> float:
    return min(max(x, EPS), 1.0 - EPS)


def lr_positive(se: float, sp: float) -> float:
    se, sp = clip(se), clip(sp)
    return se / (1.0 - sp)


def lr_negative(se: float, sp: float) -> float:
    se, sp = clip(se), clip(sp)
    return (1.0 - se) / sp


def log_lr(se: float, sp: float, fired: bool) -> float:
    return math.log(lr_positive(se, sp) if fired else lr_negative(se, sp))


def logit(p: float) -> float:
    p = clip(p)
    return math.log(p / (1.0 - p))


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


@dataclass
class Item:
    source_id: str
    lineage: str
    fired: bool
    se: float
    sp: float
    se_a: float = 0.0
    se_b: float = 0.0
    sp_a: float = 0.0
    sp_b: float = 0.0

    @property
    def llr(self) -> float:
        return log_lr(self.se, self.sp, self.fired)


def posterior(prior: float, items: list[Item]) -> float:
    return sigmoid(logit(prior) + sum(i.llr for i in items))


def collapse_by_lineage(items: list[Item]) -> tuple[list[Item], list[Item]]:
    """Keep the strongest item (largest |log LR|, ties by source id) per lineage. Returns (kept, dropped)."""
    best: dict[str, Item] = {}
    for it in sorted(items, key=lambda i: i.source_id):
        cur = best.get(it.lineage)
        if cur is None or abs(it.llr) > abs(cur.llr) + 1e-12:
            best[it.lineage] = it
    kept = [best[k] for k in sorted(best)]
    kept_ids = {i.source_id for i in kept}
    dropped = [i for i in items if i.source_id not in kept_ids]
    return kept, dropped


def sampled_interval(prior: float, items: list[Item], seed: int, n: int = 2000,
                     lo: float = 5.0, hi: float = 95.0) -> tuple[float, float, float]:
    """(mean, lo, hi) of the posterior probability when Se/Sp are drawn from their Beta posteriors."""
    if not items:
        return prior, prior, prior
    rng = np.random.default_rng(seed)
    total = np.full(n, logit(prior))
    for it in items:
        se = np.clip(rng.beta(it.se_a, it.se_b, n), EPS, 1 - EPS)
        sp = np.clip(rng.beta(it.sp_a, it.sp_b, n), EPS, 1 - EPS)
        total += np.log(se / (1 - sp)) if it.fired else np.log((1 - se) / sp)
    p = 1.0 / (1.0 + np.exp(-total))
    return float(p.mean()), float(np.percentile(p, lo)), float(np.percentile(p, hi))


def conflict_mass(items: list[Item]) -> float:
    """0 = all evidence points one way, 1 = perfectly balanced opposing evidence."""
    pos = sum(i.llr for i in items if i.llr > 0)
    neg = -sum(i.llr for i in items if i.llr < 0)
    if pos + neg <= 0:
        return 0.0
    return 2.0 * min(pos, neg) / (pos + neg)
