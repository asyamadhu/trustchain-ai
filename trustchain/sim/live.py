"""A live, controllable simulation for the dashboard.

A background thread feeds simulated cases through the real system at a chosen speed. A viewer can inject
a fault into any source while it runs, watch the probes and breaker react, and tamper with the audit chain.
The system never sees which faults are planted: it only sees evidence and probe answers, as in production.
"""
from __future__ import annotations

import heapq
import json
import tempfile
import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional

import numpy as np

import trustchain.engine.decide as engine_decide
from trustchain.audit.anchoring import check_anchors
from trustchain.core.schemas import Case, Evidence
from trustchain.runtime import System
from trustchain.sim.faults import Fault
from trustchain.sim.generator import draw_case, fit_scorer
from trustchain.sim.outcome_clock import label_arrival, pick_stream
from trustchain.sim.probe_truth import make_probe_fn
from trustchain.sim.sources import SimWorld
from trustchain.verifier.report import verify_package

DT = 45.0                 # simulated seconds between cases
FOREVER = 1e18
MAX_CASES = 8000          # a demo cap: keeps memory and disk bounded on a small host
KEEP_PACKAGES = 400       # in-memory packages; older ones stay in the audit chain

FAULT_KINDS = {
    "silent_wrong": "Misses fraud but still answers (sensitivity collapses)",
    "false_alarm": "Cries wolf (specificity collapses)",
    "stale": "Returns old data",
    "outage": "Stops answering",
    "shared_upstream": "Its upstream data vendor shifts, hitting every source that shares it",
}


class LiveSim:
    def __init__(self, seed: int = 21, base_rate: float = 0.06, on_event=None):
        tmp = Path(tempfile.mkdtemp(prefix="tc-live-"))
        self.system = System(key_path=str(tmp / "key"), checkpoint_dir=str(tmp / "cp"), samples=100)
        self.system.cfg["labels"].update(fast_horizon_s=1800.0, slow_horizon_s=14400.0)   # labels arrive within a demo
        self.system.ledger.cfg = self.system.cfg
        self.system.cfg["metamorphic"] = {"every": 5}      # re-run every 5th decision under changes that must not matter
        if on_event:
            self.system.listeners.append(on_event)
        self.rng = np.random.default_rng(seed)
        self.base_rate = base_rate
        self.faults: list[Fault] = []
        self.world = SimWorld(self.system.registry, self.faults, rho=0.85)
        self.scorer = fit_scorer(seed, base_rate, n=6000)
        self.probe_fn = make_probe_fn(self.world, np.random.default_rng(seed + 1))
        self.probe_rng = np.random.default_rng(seed + 2)
        self.t = 0.0
        self.i = 0
        self.arrivals: list[tuple[float, str, int]] = []
        self.next_learn = 86400.0
        self.mu = threading.RLock()
        self.paused = True
        self.cps = 6.0
        self.stop_flag = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.error: Optional[str] = None
        self.counts = {"cases": 0, "fraud": 0, "blocked": 0, "fraud_blocked": 0, "legit_blocked": 0, "fraud_allowed": 0}
        self.selfcheck = {"checked": 0, "ok": 0, "failed": 0, "last_ok": None}
        self.decisions: deque = deque(maxlen=60)
        self.events: deque = deque(maxlen=120)
        self.event_n = 0
        self.history: deque = deque(maxlen=500)
        self.hist_n = 0
        self.chain_status: dict = {"ok": True, "entries": 0, "first_bad_seq": None, "checked_at": 0.0}
        self.tampered: Optional[dict] = None
        self.capped = False
        self._real_posterior = None
        self._gate_logged = 0
        self.system.listeners.append(self._on_system_event)

    # ---------------- events ----------------
    def log(self, kind: str, text: str) -> None:
        self.event_n += 1
        self.events.append({"i": self.event_n, "t": self.t, "kind": kind, "text": text})

    def _on_system_event(self, e: dict) -> None:
        if e.get("type") == "breaker":
            self.log("breaker", f"{e['source_id']}: {e['from']} to {e['to']}"
                     + (f" (P below contract {e['p_any_below']:.3f})" if e.get("p_any_below") is not None else ""))
        elif e.get("type") == "gate":
            self._gate_logged += 1
            if self._gate_logged == 1 or self._gate_logged % 25 == 0:
                self.log("gate", f"SELF-CHECK FAILED ({', '.join(e['failed'][:3])}). Decision held for review instead of released. "
                         f"{self._gate_logged} held so far.")
        elif e.get("type") == "learning":
            self.log("learning", "parameter update " + ("accepted" if e.get("accepted") else "rejected by the gate"))

    # ---------------- control ----------------
    def start(self) -> None:
        if self.thread is None or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()
        self.paused = False

    def pause(self) -> None:
        self.paused = True

    def shutdown(self) -> None:
        self.stop_flag.set()
        self.fix_bug()

    def set_speed(self, cps: float) -> None:
        self.cps = float(min(max(cps, 0.5), 25.0))

    def inject(self, kind: str, source_id: str, severity: float = 0.1, probe_aware: bool = False) -> dict:
        if kind not in FAULT_KINDS:
            raise ValueError("unknown fault kind")
        if source_id not in self.system.registry.specs:
            raise ValueError("unknown source")
        with self.mu:
            sev = min(max(float(severity), 0.0), 1.0)
            ph = 1.0 if probe_aware and kind in ("silent_wrong", "false_alarm") else 0.0
            if kind == "silent_wrong":
                f = Fault("silent_wrong", source_id, self.t, FOREVER, se=sev, probe_honest=ph)
            elif kind == "false_alarm":
                f = Fault("silent_wrong", source_id, self.t, FOREVER, sp=sev, probe_honest=ph)
            elif kind == "shared_upstream":
                f = Fault("shared_upstream", self.system.registry.specs[source_id].lineage, self.t, FOREVER, se=sev, sp=min(0.6, 0.5 + sev))
            else:
                f = Fault(kind, source_id, self.t, FOREVER)
            self.faults.append(f)
            self.log("fault", f"FAULT PLANTED on {source_id}: {FAULT_KINDS[kind].lower()}"
                     + (" (answers probes honestly)" if ph else "") + ". The system is not told.")
            return {"kind": kind, "target": f.target, "at": self.t}

    def clear_faults(self) -> int:
        with self.mu:
            n = 0
            for f in self.faults:
                if f.active(self.t):
                    f.end = self.t
                    n += 1
            if n:
                self.log("fault", f"{n} fault{'s' if n != 1 else ''} cleared. The source is healthy again; the system has to notice.")
            return n

    # ---------------- engine bug demo ----------------
    def inject_bug(self) -> dict:
        """Put a real defect in the decision code: the fusion step silently ignores its most informative source.
        The engine's output is then inconsistent with the evidence it lists, which the independent verifier catches."""
        with self.mu:
            if self._real_posterior is not None:
                return {"ok": False, "reason": "bug already injected"}
            real = engine_decide.posterior
            self._real_posterior = real

            def buggy(prior, items):
                if len(items) > 1:
                    items = sorted(items, key=lambda i: -abs(i.llr))[1:]
                return real(prior, items)
            engine_decide.posterior = buggy
            self._gate_logged = 0
            self.log("bug", "BUG INJECTED into the decision code (fusion ignores its strongest source). The system is not told.")
            return {"ok": True}

    def fix_bug(self) -> dict:
        with self.mu:
            if self._real_posterior is None:
                return {"ok": False, "reason": "no bug injected"}
            engine_decide.posterior = self._real_posterior
            self._real_posterior = None
            self.log("bug", "Decision code fixed.")
            return {"ok": True}

    # ---------------- tamper demo ----------------
    def tamper(self) -> dict:
        """Edit one stored decision in the chain, as an attacker with database access would."""
        with self.mu:
            rows = self.system.db.query("SELECT seq, payload FROM chain WHERE kind='decision' ORDER BY seq DESC LIMIT 80")
            if not rows or self.tampered:
                return {"ok": False, "reason": "already tampered" if self.tampered else "no decision recorded yet"}
            parsed = [(int(r["seq"]), r["payload"], json.loads(r["payload"])) for r in rows[3:] or rows]
            # the most telling forgery: release a payment that was held
            pick = next((x for x in parsed if x[2]["package"]["action"] in ("HOLD", "ESCALATE")), parsed[0])
            seq, raw, d = pick
            before = d["package"]["action"]
            d["package"]["action"] = "ALLOW" if before in ("HOLD", "ESCALATE") else "HOLD"
            self.system.db.execute("UPDATE chain SET payload=? WHERE seq=?", (json.dumps(d, sort_keys=True), seq))
            self.tampered = {"seq": seq, "original": raw, "package_id": d["package"]["package_id"],
                             "case_id": d["package"]["case"]["case_id"], "from": before, "to": d["package"]["action"]}
            self.log("tamper", f"Someone edited chain entry {seq}: {self.tampered['case_id']} changed from {before} to {d['package']['action']}.")
            self._check_chain()
            return {"ok": True, **{k: v for k, v in self.tampered.items() if k != "original"}}

    def restore(self) -> dict:
        with self.mu:
            if not self.tampered:
                return {"ok": False, "reason": "nothing to restore"}
            self.system.db.execute("UPDATE chain SET payload=? WHERE seq=?", (self.tampered["original"], self.tampered["seq"]))
            self.log("tamper", f"Chain entry {self.tampered['seq']} restored.")
            self.tampered = None
            self._check_chain()
            return {"ok": True}

    def _check_chain(self) -> None:
        v = self.system.chain.verify()
        self.chain_status = {"ok": v.ok, "entries": v.entries, "first_bad_seq": v.first_bad_seq, "checked_at": time.time()}

    # ---------------- the loop ----------------
    def _loop(self) -> None:
        while not self.stop_flag.is_set():
            if self.paused:
                time.sleep(0.1)
                continue
            t0 = time.monotonic()
            try:
                with self.mu:
                    for _ in range(max(1, round(self.cps * 0.25))):
                        if self.counts["cases"] >= MAX_CASES:
                            self.paused, self.capped = True, True
                            self.log("info", f"Demo cap of {MAX_CASES} cases reached. Press Reset to start over.")
                            break
                        self._step()
                    if time.time() - self.chain_status["checked_at"] > 3.0:
                        self._check_chain()
            except Exception as e:  # noqa: BLE001 - surface to the dashboard instead of dying silently
                self.error = f"{type(e).__name__}: {e}"
                self.paused = True
                self.log("error", self.error)
            time.sleep(max(0.0, 0.25 - (time.monotonic() - t0)))

    def _deliver(self, upto: float) -> None:
        while self.arrivals and self.arrivals[0][0] <= upto:
            ts, cid, y = heapq.heappop(self.arrivals)
            self.system.submit_label(cid, y, "reviewer_pool", ts)

    def _step(self) -> None:
        s = self.system
        self.t += DT
        t = self.t
        self._deliver(t)
        s.run_probes(self.probe_fn, t, self.probe_rng)
        if t >= self.next_learn:
            s.refresh_calibration()
            s.learn_and_gate(t)
            self.next_learn += 86400.0
        c = draw_case(self.rng, self.base_rate)
        cid = f"live-{self.i:06d}"
        self.i += 1
        sig = self.world.signals(c["truth"], t, self.rng)
        evs = [Evidence(source_id=k, fired=v["fired"], observed_at=v["observed_at"]) for k, v in sig.items()]
        s.unavailable = {k for k in s.registry.ids() if not self.world.is_available(k, t)}
        stream = pick_stream(self.rng)
        pkg = s.decide_case(Case(case_id=cid, amount=c["amount"], prior=self.scorer.predict(c["features"]), created_at=t), evs, t, stream)
        heapq.heappush(self.arrivals, (label_arrival(c["truth"], stream, t, s.cfg["labels"], self.rng), cid, c["truth"]))
        rel = s.audits[pkg["package_id"]]["release"]
        released = rel["action"]                                  # what actually happened (HOLD if the self-check failed)
        blocked = released in ("HOLD", "ESCALATE")
        k = self.counts
        k["cases"] += 1
        k["fraud"] += c["truth"]
        k["blocked"] += blocked
        k["fraud_blocked"] += blocked and c["truth"] == 1
        k["legit_blocked"] += blocked and c["truth"] == 0
        k["fraud_allowed"] += (not blocked) and c["truth"] == 1
        used = [r["source_id"] for r in pkg["evidence"] if r["state"] == "used"]
        self.decisions.append({"package_id": pkg["package_id"], "case_id": cid, "t": t, "action": released, "gated": rel["gated"], "p": pkg["p"],
                               "amount": c["amount"], "truth": c["truth"], "used": used,
                               "conflict": pkg["conflict"]["mass"], "fired": {x: v["fired"] for x, v in sig.items()}})
        if self.i % 15 == 0:                                   # the system audits itself on a sample of its own decisions
            self._self_check(pkg)
        if self.i % 3 == 0:
            self.hist_n += 1
            self.history.append({"i": self.hist_n, "t": t, "p": {sid: round(s.health.p_below_floor(sid, t)["p_any_below"], 4)
                                                                  for sid in s.registry.ids()}})
        while len(s.packages) > KEEP_PACKAGES:
            s.packages.pop(next(iter(s.packages)))

    def _self_check(self, pkg: dict) -> None:
        cp = json.loads(json.dumps(pkg))
        v = verify_package(cp)
        a = check_anchors(json.loads(json.dumps(pkg)), self.system.chain, self.system.snapshots)
        ok = bool(v["ok"] and a["ok"])
        sc = self.selfcheck
        sc["checked"] += 1
        sc["ok" if ok else "failed"] += 1
        sc["last_ok"] = ok

    # ---------------- state for the dashboard ----------------
    def state(self, since: int = 0) -> dict:
        with self.mu:
            s = self.system
            active = [f for f in self.faults if f.active(self.t)]
            srcs = []
            for sid in s.registry.ids():
                h = s.health.p_below_floor(sid, self.t)
                spec = s.registry.specs[sid]
                fl = [f for f in active if f.target in (sid, spec.lineage)]
                srcs.append({"id": sid, "lineage": spec.lineage, "trust": s.registry.trust[sid].value,
                             "p_below": round(h["p_any_below"], 4), "se": round(h["se_mean"], 3), "sp": round(h["sp_mean"], 3),
                             "n_probes": round(h["n"], 1), "floor_se": spec.floor_se, "floor_sp": spec.floor_sp,
                             "fault": ({"type": fl[0].type, "se": fl[0].se, "sp": fl[0].sp, "probe_honest": fl[0].probe_honest} if fl else None)})
            seq, head = s.chain.head()
            return {"running": bool(self.thread and self.thread.is_alive() and not self.paused), "paused": self.paused,
                    "capped": self.capped, "error": self.error, "cps": self.cps, "t": self.t, "day": self.t / 86400.0,
                    "counts": dict(self.counts), "sources": srcs,
                    "fault_kinds": FAULT_KINDS,
                    "decisions": list(self.decisions)[-14:][::-1],
                    "events": [e for e in self.events][-40:][::-1],
                    "history": [h for h in self.history if h["i"] > since], "hist_n": self.hist_n,
                    "chain": {**self.chain_status, "head_seq": seq, "head_hash": head[:16]},
                    "tampered": ({k: v for k, v in self.tampered.items() if k != "original"} if self.tampered else None),
                    "selfcheck": dict(self.selfcheck), "gate": dict(s.gate_stats), "engine_bug": self._real_posterior is not None,
                    "invariants": {k: s.meta[k] for k in ("runs", "checked", "failed", "last", "failures")},
                    "labels": s.ledger.counts()}
