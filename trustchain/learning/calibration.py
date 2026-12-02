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


BAND_EDGES = [0.0, 0.01, 0.05, 0.2, 0.6, 1.0000001]


def band_report(rows: list[dict]) -> dict:
    """Reliability by risk band (weighted like calibration_report) plus Brier skill versus the prior alone.
    Overall ECE is dominated by the near-zero band, so look at each band and at the skill score.
    skill = 1 - Brier(system) / Brier(prior): positive means the evidence added information beyond the scorer."""
    import json
    data = []
    for r in rows:
        if r["label"] is None:
            continue
        w = ipw_weight(r["propensity"])
        if w is None:
            continue
        prior = json.loads(r["signals"]).get("prior")
        data.append((r["p"], prior, int(r["label"]), min(w, 50.0)))
    bands = []
    for lo, hi in zip(BAND_EDGES[:-1], BAND_EDGES[1:]):
        sel = [d for d in data if lo <= d[0] < hi]
        sw = sum(d[3] for d in sel)
        bands.append({"lo": lo, "hi": min(hi, 1.0), "n": len(sel),
                      "mean_p": sum(d[0] * d[3] for d in sel) / sw if sw else None,
                      "observed": sum(d[2] * d[3] for d in sel) / sw if sw else None})
    tot = sum(d[3] for d in data)
    have_prior = [d for d in data if d[1] is not None]
    skill = None
    if have_prior and tot:
        wt = sum(d[3] for d in have_prior)
        b_sys = sum(d[3] * (d[0] - d[2]) ** 2 for d in have_prior) / wt
        b_pri = sum(d[3] * (d[1] - d[2]) ** 2 for d in have_prior) / wt
        skill = 1.0 - b_sys / b_pri if b_pri > 0 else None
    return {"bands": bands, "brier_skill_vs_prior": skill, "n": len(data)}
