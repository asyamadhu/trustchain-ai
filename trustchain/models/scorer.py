"""Prior risk scorer: transaction features -> prior fraud probability (logistic regression)."""
from __future__ import annotations

import math

import numpy as np
from sklearn.linear_model import LogisticRegression

FEATURES = ["log_amount", "night", "new_device", "velocity_1h"]


def vectorise(features: dict) -> list[float]:
    return [float(features[k]) for k in FEATURES]


class RiskScorer:
    def __init__(self):
        self.model = LogisticRegression(max_iter=1000, C=1.0)
        self.fitted = False

    def fit(self, rows: list[dict], labels: list[int]) -> "RiskScorer":
        X = np.array([vectorise(r) for r in rows])
        self.model.fit(X, np.array(labels))
        self.fitted = True
        return self

    def predict(self, features: dict) -> float:
        if not self.fitted:
            raise RuntimeError("scorer is not fitted")
        p = float(self.model.predict_proba(np.array([vectorise(features)]))[0, 1])
        return min(max(p, 1e-4), 0.95)

    @staticmethod
    def amount_feature(amount: float) -> float:
        return math.log1p(amount)
