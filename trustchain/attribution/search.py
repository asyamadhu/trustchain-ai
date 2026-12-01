"""Search for the smallest set of evidence whose change repairs a failed decision: singles, then pairs of the top 3."""
from __future__ import annotations

from itertools import combinations
from typing import Optional

from trustchain.core.schemas import Policy
from trustchain.attribution.interventions import (
    CORRECT, NEUTRALIZE, Intervention, is_failure, live_items, outcome_after,
)

MIN_MOVE = 0.02


def attribute(pkg: dict, label: Optional[int], policy: Policy) -> dict:
    base = {"package_id": pkg["package_id"], "decided_action": pkg["action"], "p": pkg["p"], "label": label}
    if label is None:
        return {**base, "status": "unverifiable", "sources": {},
                "note": "No outcome label is available, so nothing can be called a failure."}
    if not is_failure(pkg["action"], label):
        return {**base, "status": "no_failure", "sources": {}}
    sources = [i.source_id for i in live_items(pkg)]
    if not sources:
        return {**base, "status": "unidentified", "sources": {},
                "note": "No evidence was used: the failure comes from the prior or the policy."}

    def repaired(ivs):
        o = outcome_after(pkg, policy, tuple(ivs), label)
        return (not is_failure(o["action"], label)), o

    singles = {}
    for s in sources:
        rn, on = repaired([Intervention(s, NEUTRALIZE)])
        rc, oc = repaired([Intervention(s, CORRECT)])
        toward = (lambda p: p - pkg["p"]) if label == 1 else (lambda p: pkg["p"] - p)
        move = max(toward(on["p"]), toward(oc["p"]))
        singles[s] = {"neutralize_repairs": rn, "correct_repairs": rc, "move_toward_truth": move}
    labels = {}
    for s, r in singles.items():
        if r["neutralize_repairs"]:
            labels[s] = "necessary"
        elif r["correct_repairs"]:
            labels[s] = "individually_sufficient"
        elif r["move_toward_truth"] >= MIN_MOVE:
            labels[s] = "contributing"
        else:
            labels[s] = "unidentified"
    top = sorted(sources, key=lambda s: -singles[s]["move_toward_truth"])[:3]
    pairs = []
    if not any(v in ("necessary", "individually_sufficient") for v in labels.values()):
        for a, b in combinations(top, 2):
            for kind in (NEUTRALIZE, CORRECT):
                ok, _ = repaired([Intervention(a, kind), Intervention(b, kind)])
                if ok:
                    pairs.append({"sources": [a, b], "kind": kind})
                    for s in (a, b):
                        if labels[s] in ("contributing", "unidentified"):
                            labels[s] = "interacting"
    order = {"necessary": 0, "individually_sufficient": 1, "interacting": 2, "contributing": 3, "unidentified": 4}
    ranked = sorted(sources, key=lambda s: (order[labels[s]], -singles[s]["move_toward_truth"], s))
    status = "identified" if any(labels[s] != "unidentified" for s in sources) else "unidentified"
    return {**base, "status": status, "sources": {s: {"label": labels[s], **singles[s]} for s in ranked},
            "pairs": pairs, "searched": {"singles": len(sources) * 2, "pairs_among_top": top}}
