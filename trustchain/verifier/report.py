"""Combined verification report."""
from __future__ import annotations

from trustchain.verifier.ablation import ablate
from trustchain.verifier.omission import audit_omissions
from trustchain.verifier.replay import replay


def verify_package(pkg: dict) -> dict:
    try:
        rep = replay(pkg)
    except (KeyError, TypeError, ValueError) as e:
        return {"ok": False, "error": f"malformed package: {e!r}", "checks": []}
    out = {"ok": rep["ok"], "replay": rep, "ablation": ablate(pkg), "omissions": audit_omissions(pkg)}
    return out
