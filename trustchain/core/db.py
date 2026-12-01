"""SQLite storage."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS chain(
  seq INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
  payload_hash TEXT NOT NULL, prev_hash TEXT NOT NULL, entry_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outcomes(
  case_id TEXT PRIMARY KEY, action TEXT NOT NULL, p REAL NOT NULL, amount REAL NOT NULL,
  decided_at REAL NOT NULL, stream TEXT NOT NULL, state TEXT NOT NULL, label INTEGER,
  propensity REAL NOT NULL, audited INTEGER NOT NULL DEFAULT 0, matures_at REAL,
  observed_at REAL, signals TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS snapshots(
  version INTEGER PRIMARY KEY, created_at REAL NOT NULL, params TEXT NOT NULL,
  hash TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS probes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL, ts REAL NOT NULL,
  truth INTEGER NOT NULL, fired INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, label INTEGER NOT NULL,
  reviewer TEXT NOT NULL, ts REAL NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '');
"""


class Database:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self._depth = 0
        with self.lock:
            if path != ":memory:":
                # WAL + NORMAL: durable across crashes of the process, and far fewer slow disk syncs
                self.conn.execute("PRAGMA journal_mode=WAL")
                self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self.lock:
            cur = self.conn.execute(sql, params)
            if self._depth == 0:
                self.conn.commit()
            return cur

    def executemany(self, sql: str, rows: list) -> None:
        with self.lock:
            self.conn.executemany(sql, rows)
            if self._depth == 0:
                self.conn.commit()

    @contextmanager
    def transaction(self):
        """Group several writes into one commit (also makes them atomic)."""
        with self.lock:
            self._depth += 1
            try:
                yield self
            except BaseException:
                self._depth -= 1
                if self._depth == 0:
                    self.conn.rollback()
                raise
            self._depth -= 1
            if self._depth == 0:
                self.conn.commit()

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    def close(self) -> None:
        with self.lock:
            self.conn.close()
