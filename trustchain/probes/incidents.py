"""Group breaker transitions into incidents: one incident per source from the moment it leaves
TRUSTED until it is TRUSTED again. Quarantine/retest cycles inside that span are one incident."""
from __future__ import annotations


def group_incidents(events: list[dict]) -> list[dict]:
    open_: dict[str, dict] = {}
    out: list[dict] = []
    for e in sorted(events, key=lambda x: x["t"]):
        sid = e["source_id"]
        inc = open_.get(sid)
        if inc is None:
            if e["from"] == "trusted":
                inc = {"source_id": sid, "start": e["t"], "end": None, "transitions": 0, "failed_retests": 0}
                open_[sid] = inc
                out.append(inc)
            else:
                continue                       # history starts mid-incident; nothing to open
        inc["transitions"] += 1
        if e["from"] == "retesting" and e["to"] == "quarantined":
            inc["failed_retests"] += 1
        if e["to"] == "trusted":
            inc["end"] = e["t"]
            del open_[sid]
    return out
