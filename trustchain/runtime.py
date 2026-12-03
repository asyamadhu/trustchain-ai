"""The assembled system: engine + audit chain + ledger + probes + learning."""
from __future__ import annotations

import copy
import json
import os
import sqlite3
from typing import Callable, Optional

import numpy as np

from trustchain.audit.checkpoints import Signer, make_checkpoint, save_checkpoint, verify_against_chain, load_checkpoints
from trustchain.audit.canonical import canonical_hash
from trustchain.audit.hash_chain import HashChain
from trustchain.core.errors import DuplicateCase
from trustchain.core.config import Settings, load_default, load_policy, load_sources
from trustchain.core.db import Database
from trustchain.core.registry import Registry
from trustchain.core.schemas import Case, canonical_case_id, Evidence, Policy, SourceSpec
from trustchain.engine.decide import decide
from trustchain.learning.calibration import calibration_report
from trustchain.learning.snapshots import SnapshotStore
from trustchain.learning.source_health import learn
from trustchain.learning.update_gate import evaluate_gate
from trustchain.ledger.audit_sampling import audit_decision
from trustchain.ledger.label_validation import LabelValidator
from trustchain.ledger.outcomes import OutcomeLedger
from trustchain.probes.breaker import Breaker
from trustchain.probes.health import ProbeHealth
from trustchain.selfcheck import metamorphic
from trustchain.verifier.replay import replay
from trustchain.probes.label_health import LabelHealth
from trustchain.ledger.propensity import ipw_weight
from trustchain.probes.scheduler import ProbeScheduler

SAMPLES = 300


class System:
    def __init__(self, settings: Optional[Settings] = None, cfg: Optional[dict] = None,
                 specs: Optional[list[SourceSpec]] = None, policy: Optional[Policy] = None,
                 db_path: Optional[str] = None, key_path: Optional[str] = None,
                 checkpoint_dir: Optional[str] = None, samples: int = SAMPLES):
        self.settings = settings or Settings()
        self.cfg = copy.deepcopy(cfg or load_default())
        self.specs = specs or load_sources()
        self.policy = policy or load_policy()
        self.samples = samples
        if self.cfg.get("release_gate", {}).get("verify", True) and not 100 <= samples <= 20000:
            raise ValueError(f"samples={samples} is outside the verifier's accepted range 100..20000; with the release gate on, "
                             "every decision would fail verification and be held. Use more samples or set release_gate.verify: false")
        self.db = Database(db_path or ":memory:")
        self.chain = HashChain(self.db)
        self.registry = Registry(self.specs)
        self.base_registry = Registry(self.specs)
        self.ledger = OutcomeLedger(self.db, self.cfg)
        self.validator = LabelValidator(self.db, self.ledger, self.cfg)
        self.snapshots = SnapshotStore(self.db)
        self.health = ProbeHealth(self.registry, half_life_s=self.cfg["probe"].get("half_life_s"))
        lc = self.cfg.get("label_channel", {})
        self.label_health = (LabelHealth(self.registry, half_life_s=lc.get("half_life_s", 86400.0),
                                         weight_cap=lc.get("weight_cap", 10.0)) if lc.get("enabled", False) else None)
        self.breaker = Breaker(self.registry, self.health, self.cfg["breaker"], self.label_health, lc)
        self.scheduler = ProbeScheduler(self.cfg["probe"]["interval_s"], self.cfg["probe"]["per_source_per_round"])
        self.signer = Signer.load_or_create(key_path or self.settings.signing_key_path) if key_path else None
        self.checkpoint_dir = checkpoint_dir or self.settings.checkpoint_dir
        self.unavailable: set[str] = set()
        self.calibration: dict = {"ece": None, "n": 0, "note": "no matured labels yet"}
        self._events_seen = 0
        self.packages: dict[str, dict] = {}
        self.audits: dict[str, dict] = {}
        self.listeners: list[Callable[[dict], None]] = []
        self.meta = {"checked": 0, "failed": 0, "runs": 0, "failures": [], "last": []}
        self._n_decisions = 0
        self.gate_stats = {"checked": 0, "held": 0}
        active = self.snapshots.active_version()
        if active is None:
            v0 = self.snapshots.save(self.registry.snapshot_params(), 0.0, "initial priors")
            self.chain.append("snapshot", {"version": v0, "params_hash": canonical_hash(self.registry.snapshot_params()),
                                           "note": "initial priors"}, 0.0)
        else:
            self.registry.load_params(self.snapshots.get(active))   # resume from the last accepted parameters

    def get_package(self, package_id: str) -> Optional[dict]:
        if package_id in self.packages:
            return self.packages[package_id]
        for r in self.db.query("SELECT payload FROM chain WHERE kind='decision' AND payload LIKE ?",
                               (f'%"package_id":"{package_id}"%',)):
            import json
            pkg = json.loads(r["payload"])["package"]
            if pkg["package_id"] == package_id:
                return pkg
        return None

    # ---------------- decisions ----------------
    def emit(self, event: dict) -> None:
        for fn in self.listeners:
            try:
                fn(event)
            except Exception:  # a broken listener must never break decisions
                pass

    def decide_case(self, case: Case, evidence: list[Evidence], now: float, stream: str = "slow") -> dict:
        if self.ledger.get(case.case_id) is not None:      # cheap early exit; the real guard is inside the transaction
            raise DuplicateCase(f"case_id {case.case_id!r} already has a decision")
        pkg = decide(case, evidence, self.registry, self.policy, now, unavailable=self.unavailable,
                     calibration=self.calibration, samples=self.samples,
                     tolerance_s=self.cfg.get("tolerance_s", 1.0),
                     context={"snapshot_version": self.snapshots.active_version()})
        release = self._release_gate(pkg)
        audited, prop = audit_decision(case.case_id, release["action"], pkg["p"], self.cfg["audit"], self.settings.seed)
        audit = {"audited": audited, "observation_propensity": prop, "release": release}
        fired = {r["source_id"]: r["fired"] for r in pkg["evidence"]
                 if r["state"] in ("used", "fetched_unused") and r["reason"] != "superseded"}
        try:
            with self.db.transaction():      # the DB lock is held for the whole block: check + write are atomic
                if self.ledger.get(case.case_id) is not None:
                    raise DuplicateCase(f"case_id {case.case_id!r} already has a decision")
                self.chain.append("decision", {"package": pkg, "audit": audit}, now)
                self.ledger.record_decision(case.case_id, release["action"], pkg["p"], case.amount, now, stream, prop,
                                            audited, {"prior": case.prior, "fired": fired})
        except sqlite3.IntegrityError as e:  # another process won the race; the transaction rolled back
            raise DuplicateCase(f"case_id {case.case_id!r} already has a decision") from e
        self.packages[pkg["package_id"]] = pkg
        self.audits[pkg["package_id"]] = audit
        self._maybe_metamorphic(case, evidence, now, pkg)
        if release["gated"]:
            self.gate_stats["held"] += 1
            self.emit({"type": "gate", "case_id": case.case_id, "failed": release["failed"], "t": now})
        self.gate_stats["checked"] += 1
        self.emit({"type": "decision", "case_id": case.case_id, "action": release["action"], "p": pkg["p"], "t": now})
        return pkg

    def _release_gate(self, pkg: dict) -> dict:
        """Self-verification before release: the independent replay must agree with the engine, or the case is held.

        A failure means the engine and the verifier disagree, so one of them is wrong and the decision cannot be trusted.
        The safe response is HOLD (review by a person). The original package is still recorded, unchanged, so the
        disagreement can be investigated. The cost is availability: a broken engine holds every case until fixed."""
        if not self.cfg.get("release_gate", {}).get("verify", True):
            return {"verified": None, "gated": False, "action": pkg["action"], "failed": []}
        try:
            rep = replay(json.loads(json.dumps(pkg)))
            failed = [c["name"] for c in rep["checks"] if not c["ok"]]
            ok = bool(rep["ok"]) and not failed
        except Exception as e:  # noqa: BLE001 - an unverifiable decision is not released
            failed, ok = [f"verifier_error: {type(e).__name__}"], False
        if ok:
            return {"verified": True, "gated": False, "action": pkg["action"], "failed": []}
        return {"verified": False, "gated": True, "action": "HOLD", "engine_action": pkg["action"], "failed": failed[:8]}

    def _maybe_metamorphic(self, case: Case, evidence: list[Evidence], now: float, pkg: dict) -> None:
        """Every `metamorphic.every`-th decision (0 = never) is re-run under changes that must not matter."""
        every = int(self.cfg.get("metamorphic", {}).get("every", 0))
        self._n_decisions += 1
        if every <= 0 or self._n_decisions % every:
            return
        try:
            res = metamorphic.run(case, evidence, self.registry, self.policy, now, pkg, unavailable=self.unavailable,
                                  calibration=self.calibration, samples=self.samples, tolerance_s=self.cfg.get("tolerance_s", 1.0))
        except Exception as e:  # noqa: BLE001 - a broken checker must not break decisions; it is reported
            res = [{"name": "error", "label": "Self-check could not run", "ok": False, "detail": f"{type(e).__name__}: {e}"}]
        m = self.meta
        m["runs"] += 1
        m["checked"] += len(res)
        m["last"] = res
        for r in res:
            if not r["ok"]:
                m["failed"] += 1
                m["failures"] = (m["failures"] + [{"case_id": case.case_id, **r}])[-20:]
                self.emit({"type": "invariant_violation", "case_id": case.case_id, "name": r["name"], "detail": r["detail"]})

    # ---------------- labels ----------------
    def submit_label(self, case_id: str, label: int, reviewer: str, ts: float) -> tuple[str, str]:
        try:
            case_id = canonical_case_id(case_id)
        except ValueError:
            return "rejected", "invalid_case_id"
        with self.db.transaction():
            status, reason = self.validator.submit(case_id, label, reviewer, ts)
            if status == "accepted":
                self.chain.append("outcome", {"case_id": case_id, "label": label, "reviewer": reviewer}, ts)
                self._feed_label_channel(case_id, label)
        return status, reason

    def _feed_label_channel(self, case_id: str, label: int) -> None:
        if self.label_health is None:
            return
        row = self.ledger.get(case_id)
        w = ipw_weight(row["propensity"]) if row else None
        if row is None or w is None:
            return
        for sid, fired in json.loads(row["signals"]).get("fired", {}).items():
            if sid in self.registry.specs:
                self.label_health.record_label(sid, int(label), bool(fired), row["decided_at"], w)

    def refresh_calibration(self) -> dict:
        rep = calibration_report(self.ledger.matured())
        self.calibration = {"ece": rep["ece"], "n": rep["n"], "brier": rep["brier"]}
        return self.calibration

    # ---------------- probes and breaker ----------------
    def run_probes(self, probe_fn: Callable[[str, int, float], Optional[bool]], now: float,
                   rng: np.random.Generator) -> list[dict]:
        """Run every probe round that has come due by `now`, each at its own timestamp."""
        events: list[dict] = []
        for t in self.scheduler.ticks_until(now):
            events += self._probe_round(probe_fn, t, rng)
        return events

    def _probe_round(self, probe_fn, t: float, rng: np.random.Generator) -> list[dict]:
        before = len(self.breaker.events)
        rows = []
        with self.db.transaction():
            for sid, truth in self.scheduler.plan(self.registry.ids(), rng):
                fired = probe_fn(sid, truth, t)
                if fired is None:
                    continue
                self.health.record(sid, truth, fired, t)
                rows.append((sid, t, truth, int(fired)))
            self.db.executemany("INSERT INTO probes(source_id, ts, truth, fired) VALUES (?,?,?,?)", rows)
            self.breaker.evaluate_all(t)
            new = self.breaker.events[before:]
            for e in new:
                self.chain.append("breaker", e, t)
        for e in new:
            self.emit({"type": "breaker", **e})
        return new

    # ---------------- learning ----------------
    def learn_and_gate(self, now: float, holdout_frac: float = 0.3) -> dict:
        rows = sorted(self.ledger.matured(), key=lambda r: r["observed_at"])
        k = int(len(rows) * (1 - holdout_frac))
        train, held = rows[:k], rows[k:]
        candidate, stats = learn(self.base_registry, train)
        gate = evaluate_gate(self.registry, candidate, held, self.policy, self.cfg)
        result = {"accepted": gate.accepted, "reasons": gate.reasons, "metrics": gate.metrics, "learn": stats}
        if gate.accepted:
            self.registry.params = {k_: v.model_copy() for k_, v in candidate.items()}
            v = self.snapshots.save(self.registry.snapshot_params(), now, "accepted update")
            self.chain.append("snapshot", {"version": v, "params_hash": canonical_hash(self.registry.snapshot_params()),
                                           "note": "accepted update"}, now)
            result["snapshot"] = v
        self.chain.append("learning", result, now)
        self.emit({"type": "learning", "accepted": gate.accepted, "reasons": gate.reasons})
        return result

    def rollback(self, version: Optional[int], now: float) -> int:
        v = self.snapshots.rollback(version)
        self.registry.load_params(self.snapshots.get(v))
        self.chain.append("rollback", {"version": v}, now)
        return v

    # ---------------- integrity ----------------
    def checkpoint(self, ts: Optional[float] = None) -> dict:
        if self.signer is None:
            raise RuntimeError("no signing key configured")
        cp = make_checkpoint(self.chain, self.signer, ts)
        save_checkpoint(cp, self.checkpoint_dir)
        return cp

    def integrity(self) -> dict:
        v = self.chain.verify()
        cps = []
        # Verify against a key that does not come from the checkpoint file: CHECKPOINT_PUBKEY (set in the
        # environment or published elsewhere) or, failing that, this process's own signing key. A checkpoint
        # that carries its own public key proves nothing, because anyone can sign with a key of their choosing.
        pinned = os.environ.get("CHECKPOINT_PUBKEY") or (self.signer.public_hex if self.signer else None)
        for cp in load_checkpoints(self.checkpoint_dir):
            ok, why = verify_against_chain(cp, self.chain, pinned)
            if not pinned:
                why += " (UNPINNED: signature checked against the key inside the checkpoint)"
            cps.append({"seq": cp["seq"], "ok": ok, "detail": why})
        return {"chain_ok": v.ok, "entries": v.entries, "message": v.message, "first_bad_seq": v.first_bad_seq,
                "checkpoints": cps, "key_pinned": bool(pinned), "pinned_public_key": pinned}
