"""Metrics shared by experiments."""
from __future__ import annotations

import json
import math

from trustchain.learning.decision_diff import realised_cost


def run_cost(log: list[dict], policy) -> dict:
    """Realised cost against ground truth, plus fraud caught / missed and over-blocking."""
    total = 0.0
    fraud = missed = caught = blocked_legit = legit = 0
    for r in log:
        total += realised_cost(r["action"], r["truth"], r["amount"], policy)
        blocked = r["action"] in ("HOLD", "ESCALATE")
        if r["truth"]:
            fraud += 1
            caught += blocked
            missed += (not blocked)
        else:
            legit += 1
            blocked_legit += blocked
    return {"total_cost": total, "cost_per_case": total / max(len(log), 1), "fraud": fraud,
            "fraud_recall": caught / fraud if fraud else float("nan"), "missed_fraud": missed,
            "false_block_rate": blocked_legit / legit if legit else float("nan")}


def window(log: list[dict], t0: float, t1: float) -> list[dict]:
    return [r for r in log if t0 <= r["t"] < t1]


def logloss(log: list[dict]) -> float:
    eps = 1e-9
    return -sum(r["truth"] * math.log(max(r["p"], eps)) + (1 - r["truth"]) * math.log(max(1 - r["p"], eps))
                for r in log) / max(len(log), 1)


def estimate_se(rows: list[dict], source: str, weighted: bool) -> dict:
    """Plain ratio estimate of a source's sensitivity from ledger rows (weighted = inverse-propensity)."""
    num = den = 0.0
    n = 0
    for r in rows:
        if r["label"] != 1:
            continue
        w = (1.0 / r["propensity"]) if (weighted and r["propensity"] > 0) else 1.0
        if weighted and r["propensity"] <= 0:
            continue
        f = json.loads(r["signals"]).get("fired", {}).get(source)
        if f is None:
            continue
        n += 1
        den += w
        num += w * bool(f)
    return {"se_hat": (num / den) if den else float("nan"), "n_fraud_labels": n}
