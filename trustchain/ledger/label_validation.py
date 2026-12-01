"""Validate incoming labels before they are allowed to teach the system anything."""
from __future__ import annotations

from trustchain.core.db import Database
from trustchain.ledger.outcomes import OutcomeLedger


class LabelValidator:
    def __init__(self, db: Database, ledger: OutcomeLedger, cfg: dict):
        self.db, self.ledger, self.cfg = db, ledger, cfg

    def _log(self, case_id, label, reviewer, ts, status, reason=""):
        self.db.execute("INSERT INTO feedback(case_id,label,reviewer,ts,status,reason) VALUES (?,?,?,?,?,?)",
                        (case_id, int(label) if label in (0, 1) else -1, reviewer, ts, status, reason))
        return status, reason

    def submit(self, case_id: str, label: int, reviewer: str, ts: float) -> tuple[str, str]:
        """Returns (status, reason). status is 'accepted', 'duplicate' or 'rejected'."""
        lc = self.cfg["labels"]
        if label not in (0, 1):
            return self._log(case_id, label, reviewer, ts, "rejected", "invalid_label")
        row = self.ledger.get(case_id)
        if row is None:
            return self._log(case_id, label, reviewer, ts, "rejected", "unknown_case")
        if ts < row["decided_at"]:
            return self._log(case_id, label, reviewer, ts, "rejected", "label_before_decision")
        if row["state"] == "unobservable":
            return self._log(case_id, label, reviewer, ts, "rejected", "unobservable_case")
        recent = self.db.query("SELECT COUNT(*) AS n FROM feedback WHERE reviewer=? AND ts>=? AND status='accepted'",
                               (reviewer, ts - lc["burst_window_s"]))[0]["n"]
        if recent >= lc["burst_max_per_reviewer"]:
            return self._log(case_id, label, reviewer, ts, "rejected", "burst_quarantine")
        if row["state"] == "matured":
            if row["label"] == label:
                return self._log(case_id, label, reviewer, ts, "duplicate", "same_label_again")
            return self._log(case_id, label, reviewer, ts, "rejected", "conflicting_relabel")
        self.ledger.record_outcome(case_id, label, ts)
        return self._log(case_id, label, reviewer, ts, "accepted")
