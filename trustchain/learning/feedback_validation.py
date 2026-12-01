"""Sanity checks on a proposed parameter update, before it can go near the update gate."""
from __future__ import annotations

from trustchain.core.schemas import SourceParams


def validate_update(old: dict[str, SourceParams], new: dict[str, SourceParams], max_step: float = 0.15) -> list[dict]:
    issues = []
    for sid, o in old.items():
        n = new.get(sid)
        if n is None:
            issues.append({"source_id": sid, "issue": "missing_in_candidate"})
            continue
        for name, a, b in (("se", o.se_mean, n.se_mean), ("sp", o.sp_mean, n.sp_mean)):
            if abs(b - a) > max_step:
                issues.append({"source_id": sid, "issue": f"{name}_jump", "from": a, "to": b})
        if min(n.se_a, n.se_b, n.sp_a, n.sp_b) <= 0:
            issues.append({"source_id": sid, "issue": "non_positive_pseudocount"})
    return issues
