"""HTTP API."""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from trustchain.api.deps import client_inputs_allowed, get_system, live_guard, rate_limit, require_admin, state
from trustchain.api.websocket import hub
from trustchain.attribution.reports import render
from trustchain.audit.anchoring import check_anchors
from trustchain.verifier.mutation import mutation_report
from trustchain.attribution.search import attribute
from trustchain.core.errors import DuplicateCase
from trustchain.core.schemas import Case
from trustchain.evidence.ingestion import ingest
from trustchain.probes.incidents import group_incidents
from trustchain.learning.calibration import band_report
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
    inc = group_incidents(s.breaker.events)
    return {"sources": out, "breaker_events": s.breaker.events[-50:], "incidents": inc,
            "n_transitions": len(s.breaker.events)}


@router.post("/decide", dependencies=[Depends(require_admin)])
def decide_route(req: DecideRequest):
    s = get_system()
    now = req.now if (req.now is not None and client_inputs_allowed()) else time.time()
    evs, problems = ingest([e.model_dump() for e in req.evidence], s.registry)
    prior = req.prior if (req.prior is not None and client_inputs_allowed()) else s.cfg["prior_base_rate"]
    if req.stream not in ("fast", "slow"):
        raise HTTPException(422, "stream must be 'fast' or 'slow'")
    try:
        case = Case(case_id=req.case_id, amount=req.amount, prior=prior, created_at=now)
    except ValueError as e:                       # includes pydantic's ValidationError
        raise HTTPException(422, str(e)) from e
    try:
        pkg = s.decide_case(case, evs, now, req.stream)
    except DuplicateCase as e:
        raise HTTPException(409, str(e)) from e
    return {"package": pkg, "audit": s.audits[pkg["package_id"]], "ingest_problems": problems}


@router.get("/packages")
def packages(limit: int = 30):
    s = get_system()
    pk = list(s.packages.values())[-limit:][::-1]
    return [{"package_id": p["package_id"], "case_id": p["case"]["case_id"],
             "action": ((s.audits.get(p["package_id"]) or {}).get("release") or {}).get("action", p["action"]), "p": p["p"],
             "decided_at": p["decided_at"], "amount": p["case"]["amount"]} for p in pk]


@router.get("/packages/{package_id}")
def package(package_id: str):
    p = get_system().get_package(package_id)
    if p is None:
        raise HTTPException(404, "unknown package")
    return p


@router.get("/release/{package_id}")
def release(package_id: str):
    """What was actually released for a decision: the engine's action, or HOLD if the self-check failed."""
    a = get_system().audits.get(package_id)
    if a is None:
        raise HTTPException(404, "no release record for this package (older than this session's memory)")
    return a["release"]


@router.post("/verify/{package_id}")
def verify(package_id: str):
    p = get_system().get_package(package_id)
    if p is None:
        raise HTTPException(404, "unknown package")
    sys_ = get_system()
    out = verify_package(json.loads(json.dumps(p)))
    out["anchors"] = check_anchors(json.loads(json.dumps(p)), sys_.chain, sys_.snapshots)
    return out


@router.post("/outcomes", dependencies=[Depends(require_admin)])
def outcomes(req: OutcomeRequest):
    s = get_system()
    status, reason = s.submit_label(req.case_id, req.label, req.reviewer, req.ts if (req.ts is not None and client_inputs_allowed()) else time.time())
    if status == "rejected":
        raise HTTPException(422, reason)
    return {"status": status, "reason": reason}


@router.get("/ledger")
def ledger():
    s = get_system()
    out = summary(s.ledger, now=max([r["decided_at"] for r in s.ledger.all()] or [0.0]))
    out["calibration"] = s.refresh_calibration()
    out["reliability"] = band_report(s.ledger.matured())
    return out


@router.post("/attribute/{package_id}")
def attribute_route(package_id: str, request: Request):
    rate_limit("attribute", request, 20, 60.0)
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


@router.get("/pubkey")
def pubkey():
    """The public key checkpoints must verify against. Publish this value (README) so it is not just
    whatever the checkpoint file claims."""
    s = get_system()
    return {"public_key": s.signer.public_hex if s.signer else None}


_mut_cache: dict = {}


@router.get("/mutation")
def mutation(request: Request):
    """Tamper with recent genuine packages in known ways and report how many tampered copies are caught."""
    rate_limit("mutation", request, 6, 60.0)
    s = get_system()
    ids = list(s.packages)[-8:]
    key = (id(s), tuple(ids))
    if key not in _mut_cache:
        pk = [json.loads(json.dumps(s.get_package(i))) for i in ids if s.get_package(i)]
        pk = [p for p in pk if p.get("commitments")]
        _mut_cache.clear()
        _mut_cache[key] = mutation_report(pk, s) if len(pk) >= 2 else {"groups": {}, "rows": [], "packages": len(pk),
                                                                       "note": "need at least 2 packages with commitments"}
    return _mut_cache[key]


@router.get("/integrity")
def integrity():
    return get_system().integrity()


@router.post("/checkpoint", dependencies=[Depends(require_admin)])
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


@router.post("/learn", dependencies=[Depends(require_admin)])
def learn_route():
    s = get_system()
    return s.learn_and_gate(max([r["decided_at"] for r in s.ledger.all()] or [time.time()]))


@router.post("/rollback", dependencies=[Depends(require_admin)])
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


_job: dict = {"status": "idle"}
_job_lock = threading.Lock()


def _run_demo(scenario: str, n: int, path) -> dict:
    import tempfile
    from pathlib import Path

    from trustchain.sim.runner import run_scenario
    from trustchain.sim.scenarios import load_scenario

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
    global _live
    if _live is not None:                    # a scenario load replaces the system, so stop the live run first
        _live.shutdown()
        _live = None
    state.replace(system, {"scenario": scenario, "description": sc.description, "daily": [daily[k] for k in sorted(daily)],
                           "faults": [f.__dict__ for f in sc.faults], "n": n})
    return {"loaded": scenario, "cases": n, "breaker_events": len(system.breaker.events)}


def _job_thread(scenario: str, n: int, path) -> None:
    try:
        result = _run_demo(scenario, n, path)
        _job.update(status="done", result=result, finished_at=time.time())
    except Exception as e:  # noqa: BLE001 - report to the poller instead of dying silently
        _job.update(status="error", error=f"{type(e).__name__}: {e}", finished_at=time.time())


@router.post("/demo/load")
def demo_load(request: Request, scenario: str = "centrepiece", n: int = 600, wait: bool = False):
    """Replace the live system with a fresh one populated by a simulated scenario.

    By default the simulation runs in a background thread and this returns at once (poll /demo/status);
    small hosted instances are too slow to finish inside a proxy's request timeout. wait=true runs it inline.
    """
    import re

    from trustchain.core.config import ROOT
    if not re.fullmatch(r"[a-z_]{1,40}", scenario):
        raise HTTPException(404, "unknown scenario")
    path = ROOT / "configs" / "scenarios" / f"{scenario}.yaml"
    if not path.exists():
        raise HTTPException(404, "unknown scenario")
    if not 100 <= n <= 6000:
        raise HTTPException(422, "n must be between 100 and 6000")
    rate_limit("demo_load", request, 4, 60.0)
    if wait:
        require_admin(request)              # inline runs hold a request open; only for local/admin use
        return _run_demo(scenario, n, path)
    with _job_lock:
        if _job.get("status") == "running":
            raise HTTPException(409, "a simulation is already running; wait for it to finish")
        _job.clear()
        _job.update(status="running", scenario=scenario, n=n, started_at=time.time())
        threading.Thread(target=_job_thread, args=(scenario, n, path), daemon=True).start()
    return {"started": True, "scenario": scenario, "n": n}


@router.get("/demo/status")
def demo_status():
    out = dict(_job)
    if out.get("status") == "running":
        out["elapsed_s"] = round(time.time() - out["started_at"], 1)
    return out


@router.get("/demo/timeline")
def demo_timeline():
    s = get_system()
    return {**state.demo, "breaker_events": s.breaker.events}


# ---------------- live control room ----------------
_live = None
_live_lock = threading.Lock()


class FaultRequest(BaseModel):
    kind: str
    source_id: str
    severity: float = Field(default=0.1, ge=0.0, le=1.0)
    probe_aware: bool = False


def _need_live():
    if _live is None:
        raise HTTPException(409, "the live simulation is not running; press Start")
    return _live


@router.post("/live/start", dependencies=[Depends(live_guard)])
def live_start(request: Request, cps: float = 6.0, reset: bool = False):
    """Start (or resume) the live simulation. With reset=true, or on first use, builds a fresh system."""
    global _live
    from trustchain.sim.live import LiveSim
    rate_limit("live_start", request, 10, 60.0)
    with _live_lock:
        if _live is None or reset:
            if _live is not None:
                _live.shutdown()
            _live = LiveSim(on_event=hub.publish)
            state.replace(_live.system, {"scenario": "live", "description": "live simulation", "faults": [], "n": 0})
        _live.set_speed(cps)
        _live.start()
        return {"started": True}


@router.post("/live/pause", dependencies=[Depends(live_guard)])
def live_pause():
    _need_live().pause()
    return {"paused": True}


@router.post("/live/speed", dependencies=[Depends(live_guard)])
def live_speed(cps: float):
    _need_live().set_speed(cps)
    return {"cps": _live.cps}


@router.post("/live/fault", dependencies=[Depends(live_guard)])
def live_fault(req: FaultRequest):
    try:
        return _need_live().inject(req.kind, req.source_id, req.severity, req.probe_aware)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/live/clear", dependencies=[Depends(live_guard)])
def live_clear():
    return {"cleared": _need_live().clear_faults()}


@router.post("/live/tamper", dependencies=[Depends(live_guard)])
def live_tamper():
    return _need_live().tamper()


@router.post("/live/restore", dependencies=[Depends(live_guard)])
def live_restore():
    return _need_live().restore()


@router.get("/live/state")
def live_state(since: int = 0):
    if _live is None:
        return {"started": False}
    return {"started": True, **_live.state(since)}


@router.post("/live/bug", dependencies=[Depends(live_guard)])
def live_bug():
    return _need_live().inject_bug()


@router.post("/live/fixbug", dependencies=[Depends(live_guard)])
def live_fixbug():
    return _need_live().fix_bug()
