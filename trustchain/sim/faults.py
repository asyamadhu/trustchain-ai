"""Planted faults. Each has a window [start, end) so detection delay can be measured exactly."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Fault:
    type: str                 # silent_wrong | stale | outage | shared_upstream
    target: str               # source id (or lineage for shared_upstream)
    start: float
    end: float
    se: Optional[float] = None
    sp: Optional[float] = None
    probe_honest: float = 0.0   # P(a probe is recognised and answered with the UNFAULTED behaviour): probe-aware adversary

    def active(self, t: float) -> bool:
        return self.start <= t < self.end


def from_dict(d: dict) -> Fault:
    return Fault(type=d["type"], target=d["target"], start=float(d["start"]), end=float(d["end"]),
                 se=d.get("se"), sp=d.get("sp"), probe_honest=float(d.get("probe_honest", 0.0)))
