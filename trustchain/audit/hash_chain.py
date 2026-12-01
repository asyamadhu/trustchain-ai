"""Append-only hash chain stored in SQLite. Each entry commits to the previous one."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from trustchain.audit.canonical import canonical_hash, canonical_json, sha256_hex
from trustchain.core.db import Database

GENESIS = "0" * 64


def entry_hash(seq: int, ts: float, kind: str, payload_hash: str, prev_hash: str) -> str:
    return sha256_hex(f"{seq}|{ts!r}|{kind}|{payload_hash}|{prev_hash}")


@dataclass
class VerifyResult:
    ok: bool
    entries: int
    first_bad_seq: Optional[int] = None
    message: str = "ok"


class HashChain:
    def __init__(self, db: Database):
        self.db = db

    def head(self) -> tuple[int, str]:
        rows = self.db.query("SELECT seq, entry_hash FROM chain ORDER BY seq DESC LIMIT 1")
        if not rows:
            return 0, GENESIS
        return int(rows[0]["seq"]), rows[0]["entry_hash"]

    def append(self, kind: str, payload: dict, ts: float) -> dict:
        ts = float(ts)      # the column is REAL: hash exactly what will be read back (351000 vs 351000.0)
        with self.db.lock:
            seq, prev = self.head()
            seq += 1
            ph = canonical_hash(payload)
            eh = entry_hash(seq, ts, kind, ph, prev)
            self.db.execute(
                "INSERT INTO chain(seq, ts, kind, payload, payload_hash, prev_hash, entry_hash) "
                "VALUES (?,?,?,?,?,?,?)",
                (seq, ts, kind, canonical_json(payload), ph, prev, eh),
            )
        return {"seq": seq, "entry_hash": eh, "prev_hash": prev, "payload_hash": ph}

    def entries(self, start: int = 1, end: Optional[int] = None) -> list[dict]:
        sql = "SELECT * FROM chain WHERE seq >= ?"
        params: list = [start]
        if end is not None:
            sql += " AND seq <= ?"
            params.append(end)
        sql += " ORDER BY seq"
        return [dict(r) for r in self.db.query(sql, tuple(params))]

    def get(self, seq: int) -> Optional[dict]:
        rows = self.entries(seq, seq)
        return rows[0] if rows else None

    def verify(self) -> VerifyResult:
        import json

        prev = GENESIS
        expected = 1
        n = 0
        for e in self.entries():
            n += 1
            if e["seq"] != expected:
                return VerifyResult(False, n, expected, f"sequence gap: expected {expected}, found {e['seq']}")
            if e["prev_hash"] != prev:
                return VerifyResult(False, n, e["seq"], "prev_hash does not match previous entry")
            ph = canonical_hash(json.loads(e["payload"]))
            if ph != e["payload_hash"]:
                return VerifyResult(False, n, e["seq"], "payload does not match its hash")
            eh = entry_hash(e["seq"], e["ts"], e["kind"], ph, e["prev_hash"])
            if eh != e["entry_hash"]:
                return VerifyResult(False, n, e["seq"], "entry hash mismatch")
            prev = e["entry_hash"]
            expected += 1
        return VerifyResult(True, n)
