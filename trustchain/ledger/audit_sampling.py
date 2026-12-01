"""Randomised audit of blocked decisions in the borderline band, so their labels can be learned from."""
from __future__ import annotations

import hashlib

from trustchain.ledger.propensity import OBSERVED_NATURALLY, observation_propensity


def _u(case_id: str, seed: int) -> float:
    h = hashlib.sha256(f"{seed}|{case_id}".encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


def audit_decision(case_id: str, action: str, p: float, cfg: dict, seed: int) -> tuple[bool, float]:
    """Return (audited, propensity). Deterministic in (seed, case_id) so it can be replayed."""
    prop = observation_propensity(action, p, cfg)
    if action in OBSERVED_NATURALLY or prop <= 0:
        return False, prop
    return _u(case_id, seed) < prop, prop
