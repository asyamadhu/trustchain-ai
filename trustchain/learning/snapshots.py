"""Versioned parameter snapshots with hashes and rollback."""
from __future__ import annotations

import json
from typing import Optional

from trustchain.audit.canonical import canonical_hash, canonical_json
from trustchain.core.db import Database
from trustchain.core.errors import IntegrityError


class SnapshotStore:
    def __init__(self, db: Database):
        self.db = db

    def save(self, params: dict, ts: float, note: str = "", activate: bool = True) -> int:
        with self.db.lock:
            row = self.db.query("SELECT COALESCE(MAX(version),0)+1 AS v FROM snapshots")[0]
            v = int(row["v"])
            self.db.execute("INSERT INTO snapshots(version, created_at, params, hash, note, active) VALUES (?,?,?,?,?,0)",
                            (v, ts, canonical_json(params), canonical_hash(params), note))
            if activate:
                self.activate(v)
        return v

    def get(self, version: int) -> dict:
        rows = self.db.query("SELECT * FROM snapshots WHERE version=?", (version,))
        if not rows:
            raise KeyError(version)
        params = json.loads(rows[0]["params"])
        if canonical_hash(params) != rows[0]["hash"]:
            raise IntegrityError(f"snapshot {version} fails its hash check")
        return params

    def activate(self, version: int) -> None:
        self.get(version)
        self.db.execute("UPDATE snapshots SET active=CASE WHEN version=? THEN 1 ELSE 0 END", (version,))

    def active_version(self) -> Optional[int]:
        rows = self.db.query("SELECT version FROM snapshots WHERE active=1")
        return int(rows[0]["version"]) if rows else None

    def rollback(self, version: Optional[int] = None) -> int:
        """Activate `version`, or the one before the active one."""
        cur = self.active_version()
        if version is None:
            prev = self.db.query("SELECT MAX(version) AS v FROM snapshots WHERE version < ?", (cur or 0,))
            if not prev or prev[0]["v"] is None:
                raise ValueError("no earlier snapshot to roll back to")
            version = int(prev[0]["v"])
        self.activate(version)
        return version

    def list(self) -> list[dict]:
        return [dict(r) | {"params": None} for r in self.db.query(
            "SELECT version, created_at, hash, note, active, params FROM snapshots ORDER BY version")]
