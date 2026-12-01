"""Provenance record for one piece of evidence."""
from __future__ import annotations

from trustchain.audit.canonical import canonical_hash
from trustchain.core.schemas import Evidence, SourceSpec


def provenance(ev: Evidence, spec: SourceSpec) -> dict:
    rec = {"source_id": spec.id, "provider": spec.provider, "lineage": spec.lineage,
           "observed_at": ev.observed_at, "raw_hash": ev.raw_hash, "fired": ev.fired}
    rec["evidence_hash"] = canonical_hash(rec)
    return rec
