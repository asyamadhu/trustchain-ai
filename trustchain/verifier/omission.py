"""Omission audit: could evidence the system did NOT use have changed the decision?"""
from __future__ import annotations

from trustchain.verifier.replay import final_action, llr, post


def audit_omissions(pkg: dict) -> dict:
    case, policy = pkg["case"], pkg["policy"]
    used = [r for r in pkg["evidence"] if r["state"] == "used"]
    used_lineages = {r["lineage"] for r in used}
    base_logs = [llr(r["se"], r["sp"], r["fired"]) for r in used]
    rows = []
    for u in pkg["unfetched"]:
        if u["state"] != "available_not_fetched":
            rows.append({"source_id": u["source_id"], "state": u["state"], "could_flip": None,
                         "note": "not available, cannot be assessed"})
            continue
        if u["lineage"] in used_lineages:
            rows.append({"source_id": u["source_id"], "state": u["state"], "could_flip": False,
                         "note": "shares lineage with used evidence"})
            continue
        flips = {}
        for fired in (True, False):
            logs = base_logs + [llr(u["se"], u["sp"], fired)]
            p = post(case["prior"], logs)
            a, _, _ = final_action(p, case["amount"], policy, logs)
            flips["if_fired" if fired else "if_quiet"] = a
        rows.append({"source_id": u["source_id"], "state": u["state"], "outcomes": flips,
                     "could_flip": any(a != pkg["action"] for a in flips.values()),
                     "fetch_recommended": bool(u.get("voi", {}).get("fetch"))})
    return {"rows": rows, "material_omissions": [r["source_id"] for r in rows if r.get("could_flip")]}
