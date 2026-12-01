"""How much of the truth can we actually see?"""
from __future__ import annotations

from collections import defaultdict
from typing import Optional

from trustchain.ledger.outcomes import OutcomeLedger


def summary(ledger: OutcomeLedger, now: Optional[float] = None) -> dict:
    rows = ledger.all()
    by_action: dict[str, dict] = defaultdict(lambda: {"decided": 0, "observable": 0, "matured": 0})
    for r in rows:
        a = by_action[r["action"]]
        a["decided"] += 1
        a["observable"] += r["state"] != "unobservable"
        a["matured"] += r["state"] == "matured"
    pend = [r for r in rows if r["state"] == "pending"]
    oldest = None if (not pend or now is None) else max(now - r["decided_at"] for r in pend)
    total = len(rows)
    return {
        "counts": ledger.counts(),
        "label_coverage": (sum(1 for r in rows if r["state"] == "matured") / total) if total else 0.0,
        "by_action": dict(by_action),
        "oldest_pending_age_s": oldest,
        "note": "Blocked decisions are unobservable unless audit-sampled; unknown is never counted as legitimate.",
    }
