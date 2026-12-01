"""Simple baselines computed on the same simulated world as the full system."""
from __future__ import annotations

from trustchain.engine.actions import choose_action


def prior_only(log: list[dict], policy) -> list[dict]:
    out = []
    for r in log:
        a, _ = choose_action(r["prior"], r["amount"], policy)
        out.append({**r, "action": a.value, "p": r["prior"]})
    return out


def vote(log: list[dict], k: int = 2) -> list[dict]:
    """Hold if at least k sources fire (the usual hand-written rule)."""
    out = []
    for r in log:
        n = sum(1 for v in r["fired"].values() if v)
        out.append({**r, "action": "HOLD" if n >= k else "ALLOW"})
    return out


def any_fires(log: list[dict]) -> list[dict]:
    return vote(log, 1)
