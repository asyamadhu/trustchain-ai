"""HTTP API."""
from __future__ import annotations

import json
import time
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from trustchain.api.deps import get_system, state
from trustchain.api.websocket import hub
from trustchain.attribution.reports import render
from trustchain.attribution.search import attribute
from trustchain.core.schemas import Case
from trustchain.evidence.ingestion import ingest
from trustchain.learning.decision_diff import decision_diff, with_params
from trustchain.learning.source_health import learn
from trustchain.ledger.observability import summary
from trustchain.runtime import System
from trustchain.verifier.report import verify_package

router = APIRouter(prefix="/api")


class RawEvidence(BaseModel):
    source_id: str
    raw: Any
    observed_at: float


class DecideRequest(BaseModel):
    case_id: str = Field(min_length=1, max_length=120)
    amount: float = Field(ge=0)
    prior: Optional[float] = Field(default=None, gt=0, lt=1)
    evidence: list[RawEvidence] = []
    stream: str = "slow"
    now: Optional[float] = None


class OutcomeRequest(BaseModel):
    case_id: str
    label: int
    reviewer: str = "api"
    ts: Optional[float] = None


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/sources")
def sources():
    s = get_system()
    out = []
    for sid in s.registry.ids():
        spec, prm = s.registry.specs[sid], s.registry.params[sid]
        out.append({"id": sid, "provider": spec.provider, "lineage": spec.lineage,
                    "trust": s.registry.trust[sid].value, "se": prm.se_mean, "sp": prm.sp_mean,
                    "prior_se": spec.se, "prior_sp": spec.sp, "floor_se": spec.floor_se, "floor_sp": spec.floor_sp,
                    "probe": s.health.p_below_floor(sid)})
    return {"sources": out, "breaker_events": s.breaker.events[-50:]}


@router.post("/decide")
def decide_route(req: DecideRequest):
    s = get_system()
    now = req.now if req.now is not None else time.time()
    evs, problems = ingest([e.model_dump() for e in req.evidence], s.registry)
    prior = req.prior if req.prior is not None else s.cfg["prior_base_rate"]
    if req.stream not in ("fast", "slow"):
        raise HTTPException(422, "stream must be 'fast' or 'slow'")
    try:
        pkg = s.decide_case(Case(case_id=req.case_id, amount=req.amount, prior=prior, created_at=now), evs, now, req.stream)
    except Exception as e:  # noqa: BLE001 - surface duplicate-id etc. cleanly
        raise HTTPException(409, f"could not record decision: {e}") from e
    return {"package": pkg, "audit": s.audits[pkg["package_id"]], "ingest_problems": problems}


@router.get("/packages")
def packages(limit: int = 30):
    s = get_system()
    pk = list(s.packages.values())[-limit:][::-1]
    return [{"package_id": p["package_id"], "case_id": p["case"]["case_id"], "action": p["action"], "p": p["p"],
             "decided_at": p["decided_at"], "amount": p["case"]["amount"]} for p in pk]


@router.get("/packages/{package_id}")
def package(package_id: str):
    p = get_system().get_package(package_id)
    if p is None:
        raise HTTPException(404, "unknown package")
    return p


@router.post("/verify/{package_id}")
def verify(package_id: str):
    p = get_system().get_package(package_id)
    if p is None:
        raise HTTPException(404, "unknown package")
    return verify_package(json.loads(json.dumps(p)))


@router.post("/outcomes")
def outcomes(req: OutcomeRequest):
    s = get_system()
    status, reason = s.submit_label(req.case_id, req.label, req.reviewer, req.ts if req.ts is not None else time.time())
    if status == "rejected":
        raise HTTPException(422, reason)
    return {"status": status, "reason": reason}


@router.get("/ledger")
def ledger():
    s = get_system()
    out = summary(s.ledger, now=max([r["decided_at"] for r in s.ledger.all()] or [0.0]))
    out["calibration"] = s.refresh_calibration()
    return out


@router.post("/attribute/{package_id}")
def attribute_route(package_id: str):
    s = get_system()
    p = s.get_package(package_id)
    if p is None:
        raise HTTPException(404, "unknown package")
    row = s.ledger.get(p["case"]["case_id"])
    label = row["label"] if row and row["state"] == "matured" else None
    return render(attribute(json.loads(json.dumps(p)), label, s.policy))


@router.get("/failures")
def failures(limit: int = 20):
    """Matured cases where the decision landed on the wrong side of the outcome."""
    from trustchain.attribution.interventions import is_failure
    s = get_system()
    out = []
    for r in s.ledger.matured():
        if is_failure(r["action"], int(r["label"])):
            out.append({"package_id": f"pkg_{r['case_id']}", "case_id": r["case_id"], "action": r["action"],
                        "label": r["label"], "p": r["p"], "amount": r["amount"]})
    return out[-limit:][::-1]


@router.get("/integrity")
def integrity():
    return get_system().integrity()


@router.post("/checkpoint")
def checkpoint():
    s = get_system()
    try:
        return s.checkpoint()
    except RuntimeError as e:
        raise HTTPException(503, str(e)) from e


@router.get("/preview")
def preview():
    """Decision diff: what would the parameters learned from all matured labels have done differently?"""
    s = get_system()
    rows = s.ledger.matured()
    if not rows:
        return {"empty": True, "note": "no matured labels yet"}
    cand, stats = learn(s.base_registry, rows)
    d = decision_diff(rows[-400:], s.registry, with_params(s.registry, cand), s.policy)
    d["learn_stats"] = stats
    return d


@router.post("/learn")
def learn_route():
    s = get_system()
    return s.learn_and_gate(max([r["decided_at"] for r in s.ledger.all()] or [time.time()]))


@router.post("/rollback")
def rollback(version: Optional[int] = None):
    s = get_system()
    try:
        v = s.rollback(version, time.time())
    except (ValueError, KeyError) as e:
        raise HTTPException(422, str(e)) from e
    return {"active_version": v}


@router.get("/snapshots")
def snapshots():
    s = get_system()
    return [{k: v for k, v in r.items() if k != "params"} for r in s.snapshots.list()]


@router.post("/demo/load")
def demo_load(scenario: str = "centrepiece", n: int = 1500):
    """Replace the live system with a fresh in-memory one, populated by a simulated scenario."""
    import tempfile
    from pathlib import Path

    from trustchain.core.config import ROOT
    from trustchain.sim.runner import run_scenario
    from trustchain.sim.scenarios import load_scenario

    import re
    if not re.fullmatch(r"[a-z_]{1,40}", scenario):
        raise HTTPException(404, "unknown scenario")
    path = ROOT / "configs" / "scenarios" / f"{scenario}.yaml"
    if not path.exists():
        raise HTTPException(404, "unknown scenario")
    if not 100 <= n <= 6000:
        raise HTTPException(422, "n must be between 100 and 6000")
    sc = load_scenario(path)
    sc.n_cases = n
    tmp = Path(tempfile.mkdtemp(prefix="tc-demo-"))
    system = System(key_path=str(tmp / "key"), checkpoint_dir=str(tmp / "cp"), samples=150)
    system.listeners.append(hub.publish)
    res = run_scenario(sc, system=system)
    system.checkpoint()
    daily: dict[int, dict] = {}
    for r in res["log"]:
        d = daily.setdefault(int(r["t"] // 86400), {"day": int(r["t"] // 86400), "n": 0, "blocked": 0, "fraud": 0})
        d["n"] += 1
        d["blocked"] += r["action"] in ("HOLD", "ESCALATE")
        d["fraud"] += r["truth"]
    state.replace(system, {"scenario": scenario, "description": sc.description, "daily": [daily[k] for k in sorted(daily)],
                           "faults": [f.__dict__ for f in sc.faults], "n": n})
    return {"loaded": scenario, "cases": n, "breaker_events": len(system.breaker.events)}


@router.get("/demo/timeline")
def demo_timeline():
    s = get_system()
    return {**state.demo, "breaker_events": s.breaker.events}
