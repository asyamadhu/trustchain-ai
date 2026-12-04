"""Shared application state."""
from __future__ import annotations

import threading
from typing import Optional

from trustchain.core.config import Settings
from trustchain.runtime import System


class State:
    def __init__(self):
        self.lock = threading.RLock()
        self.system: Optional[System] = None
        self.demo: dict = {}

    def get(self) -> System:
        with self.lock:
            if self.system is None:
                s = Settings.from_env()
                self.system = System(settings=s, db_path=s.db_path, key_path=s.signing_key_path,
                                     checkpoint_dir=s.checkpoint_dir)
            return self.system

    def replace(self, system: System, demo: Optional[dict] = None) -> None:
        with self.lock:
            self.system = system
            self.demo = demo or {}


state = State()


def get_system() -> System:
    return state.get()


# ---------------- access control ----------------
import hmac  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402
from collections import defaultdict, deque  # noqa: E402

from fastapi import HTTPException, Request  # noqa: E402

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def require_admin(request: Request) -> None:
    """Write endpoints (decide, outcomes, learn, rollback, checkpoint) need the admin token.
    With no ADMIN_TOKEN configured they are open to loopback callers only (local development),
    never to the public internet. A forwarded request (X-Forwarded-For) is never treated as loopback."""
    token = os.environ.get("ADMIN_TOKEN", "")
    if token:
        if hmac.compare_digest(request.headers.get("x-admin-token", ""), token):
            return
        raise HTTPException(403, "admin token required (header X-Admin-Token)")
    host = request.client.host if request.client else ""
    if host in LOOPBACK and "x-forwarded-for" not in request.headers:
        return
    raise HTTPException(403, "this endpoint is disabled for remote callers; set ADMIN_TOKEN on the server")


def client_inputs_allowed() -> bool:
    """Client-supplied clock (`now`, `ts`) and prior are ignored unless explicitly enabled (tests, simulations)."""
    return os.environ.get("ALLOW_CLIENT_INPUTS", "") == "1"


_hits: dict[str, deque] = defaultdict(deque)     # no maxlen: a cap below the limit would make the limit unreachable


def rate_limit(bucket: str, request: Request, limit: int, per_s: float) -> None:
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
          or (request.client.host if request.client else "?"))
    q = _hits[f"{bucket}:{ip}"]
    now = time.monotonic()
    while q and now - q[0] > per_s:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, f"rate limit: at most {limit} per {int(per_s)} s")
    q.append(now)


def live_guard(request: Request) -> None:
    """The Control Room is an isolated, bounded simulation, so visitors may use it without the admin token.
    It is rate-limited per client; set LIVE_REQUIRES_ADMIN=1 to lock it behind ADMIN_TOKEN like the write routes."""
    if os.environ.get("LIVE_REQUIRES_ADMIN", "") == "1":
        require_admin(request)
        return
    rate_limit("live", request, 90, 60.0)
