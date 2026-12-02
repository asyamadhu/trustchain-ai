"""Anchor a decision package to the hash chain.

The verifier alone proves a package is consistent with itself. This module checks it against records the
package cannot rewrite: the chain entry written at decision time, the parameter snapshot that was active,
and the trust state reconstructed from the chain's breaker events. Together they answer: is this the package
that was actually issued, using the parameters and trust state that were actually in force?
"""
from __future__ import annotations

import json
from typing import Optional

from trustchain.audit.canonical import canonical_hash
from trustchain.audit.hash_chain import HashChain
from trustchain.learning.snapshots import SnapshotStore


def _find_decision(chain: HashChain, package_id: str) -> Optional[dict]:
    rows = chain.db.query("SELECT * FROM chain WHERE kind='decision' AND payload LIKE ? ORDER BY seq",
                          (f'%"package_id":"{package_id}"%',))
    for r in rows:
        payload = json.loads(r["payload"])
        if payload["package"]["package_id"] == package_id:
            return {"seq": r["seq"], "package": payload["package"]}
    return None


def check_anchors(pkg: dict, chain: HashChain, snapshots: SnapshotStore) -> dict:
    checks: list[dict] = []

    def chk(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    found = _find_decision(chain, pkg.get("package_id", ""))
    chk("on_chain", found is not None, "a decision entry with this package id exists" if found else "no such decision on the chain")
    if found is None:
        return {"ok": False, "checks": checks}
    chk("same_as_issued", canonical_hash(found["package"]) == canonical_hash(pkg),
        f"chain position {found['seq']}; the presented package must equal the one written at decision time")
    c = pkg.get("commitments")
    if not c:
        chk("commitments_present", False, "package predates commitments; cannot be anchored")
        return {"ok": False, "checks": checks, "chain_seq": found["seq"]}

    active_version: Optional[int] = None
    hashes: dict[int, str] = {}
    trust: dict[str, str] = {}
    for e in chain.entries(1, found["seq"] - 1):
        payload = json.loads(e["payload"])
        if e["kind"] == "snapshot":
            hashes[payload["version"]] = payload["params_hash"]
            active_version = payload["version"]
        elif e["kind"] == "rollback":
            active_version = payload["version"]
        elif e["kind"] == "breaker":
            trust[payload["source_id"]] = payload["to"]
    chk("snapshot_version", active_version is not None and c.get("snapshot_version") == active_version,
        f"package says {c.get('snapshot_version')}, chain says {active_version}")
    chain_hash = hashes.get(active_version) if active_version is not None else None
    chk("params_hash", chain_hash is not None and c["params_hash"] == chain_hash, "parameter hash equals the snapshot entry on the chain")
    try:
        params = snapshots.get(active_version) if active_version is not None else None
    except Exception as e:  # noqa: BLE001 - a corrupt snapshot is a failed check, not a crash
        params, detail = None, repr(e)
    else:
        detail = "stored snapshot hashes to the committed value"
    chk("snapshot_content", params is not None and chain_hash is not None and canonical_hash(params) == chain_hash, detail)
    if params:
        used_ok = all(
            all(abs(params[r["source_id"]][k] - r[k]) < 1e-12 for k in ("se_a", "se_b", "sp_a", "sp_b"))
            for r in pkg["evidence"] if r["source_id"] in params)
        chk("evidence_uses_snapshot", used_ok, "every source's Beta parameters in the package equal the committed snapshot")
    ids = sorted({r["source_id"] for r in pkg["evidence"]} | {u["source_id"] for u in pkg["unfetched"]})
    expected_trust = canonical_hash({sid: trust.get(sid, "trusted") for sid in ids})
    chk("trust_state", expected_trust == c.get("trust_hash"),
        "committed trust state equals the one rebuilt from breaker events recorded before this decision")
    chk("policy_and_code", bool(c.get("code_hash")) and c.get("engine_version") == pkg.get("engine_version"),
        f"engine {c.get('engine_version')}, code hash {str(c.get('code_hash'))[:12]}... (recorded; not independently attested)")
    return {"ok": all(x["ok"] for x in checks), "checks": checks, "chain_seq": found["seq"]}
