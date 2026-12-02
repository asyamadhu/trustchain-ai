"""Combined verification report."""
from __future__ import annotations

from trustchain.verifier.ablation import ablate
from trustchain.verifier.omission import audit_omissions
from trustchain.verifier.replay import replay


# Shown in the package but NOT recomputed by the verifier. Do not present these as verified.
NOT_VERIFIED = [
    "confidence block (interval width, calibration note)",
    "evidence_quality",
    "unfetched sources and their value-of-information numbers",
    "the prior (features -> logistic score) and the source parameters themselves",
]


def verify_package(pkg: dict) -> dict:
    try:
        rep = replay(pkg)
    except (KeyError, TypeError, ValueError) as e:
        return {"ok": False, "error": f"malformed package: {e!r}", "checks": []}
    out = {"ok": rep["ok"], "not_verified": NOT_VERIFIED, "replay": rep, "ablation": ablate(pkg), "omissions": audit_omissions(pkg)}
    return out
