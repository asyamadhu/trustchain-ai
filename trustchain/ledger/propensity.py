"""Probability that a case's true label becomes observable, given the action taken."""
from __future__ import annotations

from typing import Optional

OBSERVED_NATURALLY = ("ALLOW", "STEP_UP")   # money moves, so fraud shows up later as a dispute or chargeback
BLOCKED = ("HOLD", "ESCALATE")              # money stopped: the label is never revealed unless audited


def in_band(p: float, cfg: dict) -> bool:
    return cfg["band_lo"] <= p <= cfg["band_hi"]


def observation_propensity(action: str, p: float, cfg: dict) -> float:
    if action in OBSERVED_NATURALLY:
        return 1.0
    return float(cfg["rate"]) if in_band(p, cfg) else float(cfg.get("floor_rate", 0.0))


def ipw_weight(propensity: float) -> Optional[float]:
    """1/propensity. None means not estimable (zero propensity): never silently treated as a weight of 0 or inf."""
    return None if propensity <= 0 else 1.0 / propensity
