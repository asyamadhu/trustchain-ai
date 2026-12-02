"""Simulated evidence sources with true behaviour, shared upstreams and planted faults."""
from __future__ import annotations

from typing import Optional

import numpy as np

from trustchain.core.registry import Registry
from trustchain.sim.faults import Fault


class SimWorld:
    def __init__(self, registry: Registry, faults: list[Fault], rho: float = 0.85,
                 true_params: Optional[dict[str, tuple[float, float]]] = None,
                 hidden_corr: Optional[list] = None, probe_shift: Optional[dict] = None):
        self.specs = registry.specs
        self.faults = faults
        self.rho = rho
        self.true = {s: (sp.se, sp.sp) for s, sp in self.specs.items()}
        self.true.update(true_params or {})
        self.hidden = [(h["a"], h["b"], float(h["rho"])) for h in (hidden_corr or [])]
        self.probe_shift = probe_shift or {}
        self.groups: dict[str, list[str]] = {}
        for sid in sorted(self.specs):
            self.groups.setdefault(self.specs[sid].lineage, []).append(sid)

    def _fault(self, ftype: str, target: str, t: float) -> Optional[Fault]:
        for f in self.faults:
            if f.type == ftype and f.target == target and f.active(t):
                return f
        return None

    def effective(self, sid: str, t: float) -> tuple[float, float]:
        se, sp = self.true[sid]
        f = self._fault("silent_wrong", sid, t)
        if f:
            se = f.se if f.se is not None else se
            sp = f.sp if f.sp is not None else sp
        return se, sp

    def _upstream_params(self, lineage: str, t: float) -> tuple[float, float]:
        lead = self.groups[lineage][0]
        se, sp = self.effective(lead, t)
        f = self._fault("shared_upstream", lineage, t)
        if f:
            se = f.se if f.se is not None else se
            sp = f.sp if f.sp is not None else sp
        return se, sp

    def is_available(self, sid: str, t: float) -> bool:
        return self._fault("outage", sid, t) is None

    def is_stale(self, sid: str, t: float) -> bool:
        return self._fault("stale", sid, t) is not None

    def signals(self, truth: int, t: float, rng: np.random.Generator) -> dict[str, dict]:
        """{source_id: {'fired': bool, 'observed_at': float}} for sources that answered."""
        out: dict[str, dict] = {}
        for lineage, members in self.groups.items():
            use, usp = self._upstream_params(lineage, t)
            latent = bool(rng.random() < (use if truth else 1 - usp))
            for sid in members:
                if not self.is_available(sid, t):
                    continue
                if len(members) > 1 and rng.random() < self.rho:
                    fired = latent
                else:
                    se, sp = self.effective(sid, t)
                    if self._fault("shared_upstream", lineage, t):
                        se, sp = self._upstream_params(lineage, t)
                    fired = bool(rng.random() < (se if truth else 1 - sp))
                age = rng.uniform(1.0, 30.0)
                if self.is_stale(sid, t):
                    age = self.specs[sid].max_age_s + rng.uniform(60, 600)
                out[sid] = {"fired": fired, "observed_at": t - age}
        for a, b, rho in self.hidden:                 # undeclared dependence: b copies a, across lineages
            if a in out and b in out and rng.random() < rho:
                out[b]["fired"] = out[a]["fired"]
        return out

    def probe(self, sid: str, truth: int, t: float, rng: np.random.Generator) -> Optional[bool]:
        """Answer a known-truth probe. None = no information (outage or stale)."""
        if not self.is_available(sid, t) or self.is_stale(sid, t):
            return None
        se, sp = self.effective(sid, t)
        f = self._fault("silent_wrong", sid, t)
        if f and f.probe_honest > 0 and rng.random() < f.probe_honest:
            se, sp = self.true[sid]                       # adversary recognised the probe and answers honestly
        lineage = self.specs[sid].lineage
        if self._fault("shared_upstream", lineage, t):
            se, sp = self._upstream_params(lineage, t)
        se = min(max(se + self.probe_shift.get("se", 0.0), 0.01), 0.99)     # probes need not look like live traffic
        sp = min(max(sp + self.probe_shift.get("sp", 0.0), 0.01), 0.99)
        return bool(rng.random() < (se if truth else 1 - sp))
