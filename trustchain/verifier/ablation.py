"""Ablation: remove each used evidence item and see what changes."""
from __future__ import annotations

from trustchain.verifier.replay import final_action, llr, post


def ablate(pkg: dict) -> dict:
    case, policy = pkg["case"], pkg["policy"]
    used = [r for r in pkg["evidence"] if r["state"] == "used"]
    base_p, base_a = pkg["p"], pkg["action"]
    rows = []
    for drop in used:
        rest = [llr(r["se"], r["sp"], r["fired"]) for r in used if r["source_id"] != drop["source_id"]]
        p = post(case["prior"], rest)
        a, _, _ = final_action(p, case["amount"], policy, rest)
        rows.append({"removed": drop["source_id"], "p_without": p, "delta_p": base_p - p,
                     "action_without": a, "flips_action": a != base_a})
    rows.sort(key=lambda r: -abs(r["delta_p"]))
    return {"base_p": base_p, "base_action": base_a, "rows": rows,
            "decisive": [r["removed"] for r in rows if r["flips_action"]]}
