"""Time-validity checks. Evidence from the future would be temporal leakage."""
from __future__ import annotations

from typing import Optional


def temporal_problem(observed_at: float, now: float, max_age_s: float, tolerance_s: float = 1.0) -> Optional[str]:
    if observed_at > now + tolerance_s:
        return "future_evidence"
    if now - observed_at > max_age_s:
        return "stale"
    return None
