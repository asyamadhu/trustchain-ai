"""Four things reported separately: probability, calibration, prediction uncertainty, evidence quality."""
from __future__ import annotations

from typing import Optional


def youden(se: float, sp: float) -> float:
    return max(se + sp - 1.0, 0.0)


def evidence_quality(used_j: float, all_j: float) -> float:
    """Share of the registry's total informativeness that actually informed this decision."""
    return 0.0 if all_j <= 0 else min(used_j / all_j, 1.0)


def confidence_block(p: float, lo: float, hi: float, quality: float, calibration: Optional[dict]) -> dict:
    return {
        "probability": p,
        "prediction_uncertainty": {"lo": lo, "hi": hi, "width": hi - lo},
        "evidence_quality": quality,
        "calibration": calibration or {"ece": None, "n": 0, "note": "no matured labels yet"},
    }
