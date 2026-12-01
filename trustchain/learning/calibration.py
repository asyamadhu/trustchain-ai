"""Calibration of the system's probabilities against matured, propensity-weighted outcomes."""
from __future__ import annotations

import math

from trustchain.ledger.propensity import ipw_weight


def _weighted(rows: list[dict], max_weight: float = 50.0):
    for r in rows:
        if r["label"] is None:
            continue
        w = ipw_weight(r["propensity"])
        if w is None:
            continue
        yield r["p"], int(r["label"]), min(w, max_weight)


def calibration_report(rows: list[dict], bins: int = 10) -> dict:
    data = list(_weighted(rows))
    if not data:
        return {"ece": None, "brier": None, "logloss": None, "n": 0, "bins": []}
    tot = sum(w for _, _, w in data)
    out_bins = []
    ece = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        sel = [(p, y, w) for p, y, w in data if (lo <= p < hi) or (b == bins - 1 and p == 1.0)]
        if not sel:
            continue
        sw = sum(w for _, _, w in sel)
        mp = sum(p * w for p, _, w in sel) / sw
        my = sum(y * w for _, y, w in sel) / sw
        ece += sw / tot * abs(mp - my)
        out_bins.append({"lo": lo, "hi": hi, "mean_p": mp, "mean_y": my, "weight": sw})
    brier = sum(w * (p - y) ** 2 for p, y, w in data) / tot
    eps = 1e-9
    ll = -sum(w * (y * math.log(max(p, eps)) + (1 - y) * math.log(max(1 - p, eps))) for p, y, w in data) / tot
    return {"ece": ece, "brier": brier, "logloss": ll, "n": len(data), "bins": out_bins}
