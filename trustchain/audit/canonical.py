"""Canonical JSON and hashing. Deterministic bytes for the same logical content."""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any


def _check(o: Any) -> None:
    if isinstance(o, float) and not math.isfinite(o):
        raise ValueError("non-finite float cannot be hashed")
    if isinstance(o, dict):
        for k, v in o.items():
            if not isinstance(k, str):
                raise ValueError("dict keys must be strings")
            _check(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            _check(v)


def canonical_json(obj: Any) -> str:
    _check(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def canonical_hash(obj: Any) -> str:
    return sha256_hex(canonical_json(obj))
