"""The decision engine. Produces a self-describing decision package (a plain, hashable dict)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Iterable, Optional

import numpy as np

from trustchain.audit.canonical import canonical_hash
from trustchain.core.registry import Registry
from trustchain.core.schemas import Case, Evidence, EvidenceState, Policy, TrustState
from trustchain.engine.actions import apply_conflict_guard, choose_action
from trustchain.engine.aggregation import (
    Item, clip, collapse_by_lineage, posterior, sampled_interval,
)
from trustchain.engine.confidence import confidence_block, evidence_quality, youden
from trustchain.engine.conflicts import describe_conflict
from trustchain.engine.voi import value_of_information

ENGINE_VERSION = "1.0"


def _code_hash() -> str:
    """Hash of the engine source files that produced a decision (stdlib only, computed once at import)."""
    h = hashlib.sha256()
    for f in sorted(Path(__file__).parent.glob("*.py")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


CODE_HASH = _code_hash()


def case_seed(case_id: str) -> int:
    return int(hashlib.sha256(case_id.encode()).hexdigest()[:8], 16)


def decide(case: Case, evidence: list[Evidence], registry: Registry, policy: Policy, now: float,
           unavailable: Iterable[str] = (), calibration: Optional[dict] = None,
           samples: int = 2000, tolerance_s: float = 1.0, context: Optional[dict] = None) -> dict:
    unavailable = set(unavailable)
    records: list[dict] = []
    seen: dict[str, dict] = {}
    # newest record per source wins; older ones are marked as superseded
    for ev in sorted(evidence, key=lambda e: (e.observed_at, e.source_id)):
        spec = registry.specs.get(ev.source_id)
        if spec is None:
            continue
        prm = registry.params[ev.source_id]
        se, sp = clip(prm.se_mean), clip(prm.sp_mean)
        rec = {
            "source_id": ev.source_id, "lineage": spec.lineage, "fired": ev.fired,
            "observed_at": ev.observed_at, "age_s": now - ev.observed_at, "max_age_s": spec.max_age_s,
            "trust": registry.trust[ev.source_id].value, "se": se, "sp": sp,
            "se_a": prm.se_a, "se_b": prm.se_b, "sp_a": prm.sp_a, "sp_b": prm.sp_b,
            "raw_hash": ev.raw_hash, "state": None, "reason": None, "log_lr": 0.0,
        }
        if ev.source_id in seen:
            seen[ev.source_id].update(state=EvidenceState.FETCHED_REJECTED.value, reason="superseded")
        seen[ev.source_id] = rec
        records.append(rec)

    candidates: list[tuple[dict, Item]] = []
    for rec in records:
        if rec["state"] is not None:
            continue
        if rec["trust"] != TrustState.TRUSTED.value:
            rec.update(state=EvidenceState.FETCHED_REJECTED.value, reason="source_not_trusted")
        elif rec["observed_at"] > now + tolerance_s:
            rec.update(state=EvidenceState.FETCHED_REJECTED.value, reason="future_evidence")
        elif rec["age_s"] > rec["max_age_s"]:
            rec.update(state=EvidenceState.FETCHED_REJECTED.value, reason="stale")
        else:
            it = Item(rec["source_id"], rec["lineage"], rec["fired"], rec["se"], rec["sp"],
                      rec["se_a"], rec["se_b"], rec["sp_a"], rec["sp_b"])
            rec["log_lr"] = it.llr
            if abs(it.llr) < 1e-9:
                rec.update(state=EvidenceState.FETCHED_UNUSED.value, reason="uninformative")
            else:
                candidates.append((rec, it))

    all_items = [it for _, it in candidates]
    kept, dropped = collapse_by_lineage(all_items)
    kept_ids = {i.source_id for i in kept}
    for rec, it in candidates:
        if it.source_id in kept_ids:
            rec.update(state=EvidenceState.USED.value, reason="strongest_in_lineage" if
                       sum(1 for i in all_items if i.lineage == it.lineage) > 1 else "independent")
        else:
            rec.update(state=EvidenceState.FETCHED_UNUSED.value, reason="dependency_collapsed")

    prior = case.prior
    p_a = posterior(prior, all_items)
    b_mean, b_lo, b_hi = sampled_interval(prior, all_items, case_seed(case.case_id), samples)
    p_c = posterior(prior, kept)
    c_mean, c_lo, c_hi = sampled_interval(prior, kept, case_seed(case.case_id), samples)
    methods = {
        "A": {"p": p_a},
        "B": {"p": b_mean, "lo": b_lo, "hi": b_hi, "n_samples": samples, "seed": case_seed(case.case_id),
              "numpy": np.__version__},
        "C": {"p": p_c, "lo": c_lo, "hi": c_hi, "sampled_mean": c_mean, "n_samples": samples,
              "seed": case_seed(case.case_id), "numpy": np.__version__},
    }
    selected = policy.default_method
    p = methods[selected]["p"]
    cost_action, costs = choose_action(p, case.amount, policy)
    conflict = describe_conflict(kept)
    action, guard = apply_conflict_guard(cost_action, conflict["mass"], conflict["weight"], policy)

    fetched = {r["source_id"] for r in records}
    unfetched = []
    used_lineages = {i.lineage for i in kept}
    for sid in registry.ids():
        if sid in fetched:
            continue
        spec = registry.specs[sid]
        prm = registry.params[sid]
        row = {"source_id": sid, "lineage": spec.lineage, "cost": spec.cost,
               "se": clip(prm.se_mean), "sp": clip(prm.sp_mean),
               "trust": registry.trust[sid].value,
               "state": (EvidenceState.NOT_AVAILABLE if sid in unavailable
                         else EvidenceState.AVAILABLE_NOT_FETCHED).value}
        if row["state"] == EvidenceState.AVAILABLE_NOT_FETCHED.value:
            if row["trust"] != TrustState.TRUSTED.value:
                row["voi"] = {"gross": 0.0, "net": -spec.cost, "fetch": False, "note": "source_not_trusted"}
            elif spec.lineage in used_lineages:
                row["voi"] = {"gross": 0.0, "net": -spec.cost, "fetch": False, "note": "same_lineage_as_used"}
            else:
                row["voi"] = value_of_information(p, case.amount, row["se"], row["sp"], spec.cost, policy)
        unfetched.append(row)

    all_j = sum(youden(registry.params[s].se_mean, registry.params[s].sp_mean) for s in registry.ids())
    used_j = sum(youden(i.se, i.sp) for i in kept)
    q = evidence_quality(used_j, all_j)
    conf = confidence_block(p, methods[selected].get("lo", p), methods[selected].get("hi", p), q, calibration)

    pkg = {
        "engine_version": ENGINE_VERSION,
        "package_id": f"pkg_{case.case_id}",
        "case": case.model_dump(mode="json"),
        "decided_at": now,
        "policy": policy.snapshot(),
        "evidence": records,
        "unfetched": unfetched,
        "methods": methods,
        "selected_method": selected,
        "p": p,
        "confidence": conf,
        "conflict": conflict,
        "guard": guard,
        "expected_costs": costs,
        "action": action.value,
        "commitments": {
            "params_hash": canonical_hash(registry.snapshot_params()),
            "trust_hash": canonical_hash({sid: registry.trust[sid].value for sid in sorted(registry.ids())}),
            "engine_version": ENGINE_VERSION, "code_hash": CODE_HASH, **(context or {}),
        },
        "hashes": {
            "policy": canonical_hash(policy.snapshot()),
            "evidence": canonical_hash(records),
            "case": canonical_hash(case.model_dump(mode="json")),
        },
    }
    pkg["package_hash"] = canonical_hash({k: v for k, v in pkg.items() if k != "package_hash"})
    return pkg
