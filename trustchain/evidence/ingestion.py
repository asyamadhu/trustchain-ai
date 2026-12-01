"""Ingest raw vendor payloads into Evidence, recording what could not be used."""
from __future__ import annotations

from typing import Any

from trustchain.core.registry import Registry
from trustchain.core.schemas import Evidence
from trustchain.evidence.normalisation import normalise


def ingest(raw_items: list[dict[str, Any]], registry: Registry) -> tuple[list[Evidence], list[dict]]:
    """raw_items: [{'source_id':..., 'raw':..., 'observed_at':...}]. Returns (evidence, problems)."""
    good: list[Evidence] = []
    problems: list[dict] = []
    for item in raw_items:
        sid = item.get("source_id")
        if sid not in registry.specs:
            problems.append({"source_id": sid, "problem": "unknown_source"})
            continue
        try:
            ev = normalise(registry.specs[sid], item.get("raw"), float(item.get("observed_at")))
        except (TypeError, ValueError):
            ev = None
        if ev is None:
            problems.append({"source_id": sid, "problem": "invalid_payload"})
        else:
            good.append(ev)
    return good, problems
