"""Outcome ledger. A label is unknown until it is observed; unknown is never treated as 'legitimate'."""
from __future__ import annotations

import json
from typing import Optional

from trustchain.core.db import Database
from trustchain.core.schemas import OutcomeState


class OutcomeLedger:
    def __init__(self, db: Database, cfg: dict):
        self.db = db
        self.cfg = cfg

    def horizon(self, stream: str) -> float:
        return float(self.cfg["labels"]["fast_horizon_s" if stream == "fast" else "slow_horizon_s"])

    def record_decision(self, case_id: str, action: str, p: float, amount: float, decided_at: float,
                        stream: str, propensity: float, audited: bool, signals: Optional[dict] = None) -> str:
        if stream not in ("fast", "slow"):
            raise ValueError("stream must be 'fast' or 'slow'")
        observable = propensity > 0 and (action in ("ALLOW", "STEP_UP") or audited)
        state = OutcomeState.PENDING if observable else OutcomeState.UNOBSERVABLE
        self.db.execute(
            "INSERT OR REPLACE INTO outcomes(case_id, action, p, amount, decided_at, stream, state, label, "
            "propensity, audited, matures_at, signals) VALUES (?,?,?,?,?,?,?,NULL,?,?,?,?)",
            (case_id, action, p, amount, decided_at, stream, state.value, propensity, int(audited),
             decided_at + self.horizon(stream), json.dumps(signals or {}, sort_keys=True)))
        return state.value

    def get(self, case_id: str) -> Optional[dict]:
        rows = self.db.query("SELECT * FROM outcomes WHERE case_id=?", (case_id,))
        return dict(rows[0]) if rows else None

    def record_outcome(self, case_id: str, label: int, observed_at: float) -> str:
        """Set the label of a pending case. Returns the new state; raises on impossible transitions."""
        if label not in (0, 1):
            raise ValueError("label must be 0 or 1")
        row = self.get(case_id)
        if row is None:
            raise KeyError(case_id)
        if row["state"] == OutcomeState.UNOBSERVABLE.value:
            raise ValueError("label of an unobservable case cannot be recorded")
        if row["state"] == OutcomeState.MATURED.value:
            if row["label"] == label:
                return row["state"]
            raise ValueError("case already matured with a different label")
        self.db.execute("UPDATE outcomes SET state=?, label=?, observed_at=? WHERE case_id=?",
                        (OutcomeState.MATURED.value, label, observed_at, case_id))
        return OutcomeState.MATURED.value

    def matured(self, until: Optional[float] = None) -> list[dict]:
        sql = "SELECT * FROM outcomes WHERE state='matured'"
        params: tuple = ()
        if until is not None:
            sql += " AND observed_at <= ?"
            params = (until,)
        return [dict(r) for r in self.db.query(sql + " ORDER BY decided_at", params)]

    def all(self) -> list[dict]:
        return [dict(r) for r in self.db.query("SELECT * FROM outcomes ORDER BY decided_at")]

    def counts(self) -> dict:
        out = {s.value: 0 for s in OutcomeState}
        for r in self.db.query("SELECT state, COUNT(*) AS n FROM outcomes GROUP BY state"):
            out[r["state"]] = r["n"]
        return out
