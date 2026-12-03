"""Metamorphic self-checks (kept out of trustchain.verifier on purpose: the verifier must never import the engine).

Replay checks that a decision is reproducible from its own package. These checks ask a different question: does the
engine behave sensibly when its input is changed in a way that should not matter (or that has a known direction)?
Each check re-runs the real `decide` on a changed copy of the evidence and compares with the original decision.
"""
from __future__ import annotations

import copy
from typing import Iterable, Optional

from trustchain.core.registry import Registry
from trustchain.core.schemas import Case, Evidence, Policy
from trustchain.engine.aggregation import log_lr
from trustchain.engine.decide import decide

TOL = 1e-12

CHECKS = [
    ("order", "The order evidence arrives in does not matter"),
    ("duplicate", "Receiving the same report twice changes nothing"),
    ("older_report", "An older, contradicting report from the same source is ignored"),
    ("monotone", "Evidence pointing toward fraud never lowers P(fraud), and the reverse"),
]


def _same(a: dict, b: dict) -> bool:
    return a["action"] == b["action"] and abs(a["p"] - b["p"]) <= TOL


def run(case: Case, evidence: list[Evidence], registry: Registry, policy: Policy, now: float, base: dict,
        unavailable: Iterable[str] = (), calibration: Optional[dict] = None, samples: int = 200,
        tolerance_s: float = 1.0) -> list[dict]:
    """Returns [{name, label, ok, detail}] for the invariants that apply to this decision."""
    unavailable = set(unavailable)

    def d(evs: list[Evidence]) -> dict:
        return decide(case, evs, registry, policy, now, unavailable=unavailable, calibration=calibration,
                      samples=samples, tolerance_s=tolerance_s)

    label = dict(CHECKS)
    out: list[dict] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        out.append({"name": name, "label": label[name], "ok": bool(ok), "detail": detail})

    if len(evidence) >= 2:
        r = d(list(reversed(evidence)))
        add("order", _same(base, r), "" if _same(base, r) else f"{base['action']} p={base['p']:.6f} vs {r['action']} p={r['p']:.6f}")
    if evidence:
        r = d(list(evidence) + [copy.deepcopy(e) for e in evidence])
        add("duplicate", _same(base, r), "" if _same(base, r) else f"{base['action']} p={base['p']:.6f} vs {r['action']} p={r['p']:.6f}")
        used = [e for e in base["evidence"] if e["state"] == "used"]
        if used:
            oldest = min(e.observed_at for e in evidence)
            extra = [Evidence(source_id=u["source_id"], fired=not u["fired"], observed_at=oldest - 5.0) for u in used]
            r = d(list(evidence) + extra)
            add("older_report", _same(base, r), "" if _same(base, r) else f"{base['action']} p={base['p']:.6f} vs {r['action']} p={r['p']:.6f}")
    bad = []
    n = 0
    for u in (e for e in base["evidence"] if e["state"] == "used"):
        spec_dir = log_lr(u["se"], u["sp"], True) - log_lr(u["se"], u["sp"], False)       # >0: firing points toward fraud
        flipped = [Evidence(source_id=e.source_id, fired=(not e.fired) if e.source_id == u["source_id"] else e.fired,
                            observed_at=e.observed_at) for e in evidence]
        r = d(flipped)
        n += 1
        toward_fraud = (not u["fired"]) if spec_dir > 0 else u["fired"]          # did this flip push toward fraud?
        dp = r["p"] - base["p"]
        if (toward_fraud and dp < -TOL) or ((not toward_fraud) and dp > TOL):
            bad.append(f"{u['source_id']}: flip moved P by {dp:+.6f} the wrong way")
    if n:
        add("monotone", not bad, "; ".join(bad))
    return out
