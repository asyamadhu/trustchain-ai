"""Turn a raw vendor payload into a binary 'fired' signal."""
from __future__ import annotations

import math
from typing import Any, Optional

from trustchain.audit.canonical import canonical_hash
from trustchain.core.schemas import Evidence, SourceSpec


def normalise(spec: SourceSpec, raw: Any, observed_at: float) -> Optional[Evidence]:
    """Return Evidence, or None if the payload is unusable (None, NaN, wrong type)."""
    if isinstance(raw, dict):
        raw = raw.get("score", raw.get("flag"))
    if raw is None or isinstance(raw, str):
        return None
    if isinstance(raw, bool):
        fired = raw
    elif isinstance(raw, (int, float)):
        if isinstance(raw, float) and not math.isfinite(raw):
            return None
        fired = raw >= spec.threshold if spec.threshold is not None else bool(raw)
    else:
        return None
    if not math.isfinite(observed_at):
        return None
    return Evidence(source_id=spec.id, fired=bool(fired), observed_at=observed_at,
                    raw_hash=canonical_hash({"raw": raw if not isinstance(raw, float) else repr(raw)}))
