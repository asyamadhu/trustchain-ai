"""Human-readable failure report."""
from __future__ import annotations

PHRASE = {
    "necessary": "removing it would have prevented the failure",
    "individually_sufficient": "had it reported the truth the failure would not have happened",
    "interacting": "it only matters together with another source",
    "contributing": "it pushed the wrong way but is not decisive alone",
    "unidentified": "no effect found",
}


def render(result: dict) -> dict:
    st = result["status"]
    if st == "unverifiable":
        headline = "Cannot attribute: no outcome label is available."
    elif st == "no_failure":
        headline = "No failure: the decision was on the right side of the outcome."
    elif st == "unidentified":
        headline = "Failure found but no evidence source explains it within the search."
    else:
        first = next(iter(result["sources"].items()))
        headline = f"Decision hinged most on: {first[0]} ({PHRASE[first[1]['label']]})."
    lines = [f"{s}: {PHRASE[v['label']]}" for s, v in result.get("sources", {}).items() if v["label"] != "unidentified"]
    for pr in result.get("pairs", []):
        lines.append(f"pair {pr['sources'][0]} + {pr['sources'][1]}: {pr['kind']} repairs the decision")
    return {"headline": headline, "details": lines, **result}
