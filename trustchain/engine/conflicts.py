"""Conflict reporting."""
from __future__ import annotations

from trustchain.engine.aggregation import Item, conflict_mass


def describe_conflict(items: list[Item]) -> dict:
    pos = sum(i.llr for i in items if i.llr > 0)
    neg = -sum(i.llr for i in items if i.llr < 0)
    return {
        "mass": conflict_mass(items),
        "weight": pos + neg,
        "for_fraud": sorted(i.source_id for i in items if i.llr > 0),
        "for_legit": sorted(i.source_id for i in items if i.llr < 0),
    }
