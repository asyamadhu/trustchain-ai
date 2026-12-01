"""Synthetic transactions. Fraud has a weak signal in the features, so the prior is informative but imperfect."""
from __future__ import annotations

import math

import numpy as np

from trustchain.models.scorer import RiskScorer


def draw_case(rng: np.random.Generator, base_rate: float) -> dict:
    truth = int(rng.random() < base_rate)
    amount = float(np.exp(rng.normal(5.2 + 0.5 * truth, 1.0)))
    feats = {
        "log_amount": math.log1p(amount),
        "night": int(rng.random() < (0.45 if truth else 0.15)),
        "new_device": int(rng.random() < (0.55 if truth else 0.10)),
        "velocity_1h": int(rng.poisson(2.5 if truth else 0.7)),
    }
    return {"truth": truth, "amount": round(amount, 2), "features": feats}


def fit_scorer(seed: int, base_rate: float, n: int = 20000) -> RiskScorer:
    rng = np.random.default_rng(seed)
    rows, labels = [], []
    # train on a rebalanced sample then correct the intercept shift back to the true base rate
    for _ in range(n):
        c = draw_case(rng, 0.5)
        rows.append(c["features"])
        labels.append(c["truth"])
    scorer = RiskScorer().fit(rows, labels)
    shift = math.log(base_rate / (1 - base_rate)) - math.log(0.5 / 0.5)
    scorer.model.intercept_ = scorer.model.intercept_ + shift
    return scorer
