"""Verifier mutation sweep: tamper with genuine packages in known ways, fix the hashes so the package still
looks well-formed, and count how many tampered copies the checks catch. A permanent self-test of the verifier.

Groups
  verified     fields the verifier recomputes: every mutant must be caught by replay.
  display      fields the verifier does NOT recompute (listed in NOT_VERIFIED): survivors are expected and reported.
  coordinated  a different, internally consistent package passed off as this one: replay alone cannot catch it,
               the chain anchors must.
"""
from __future__ import annotations

import copy
import json

from trustchain.audit.anchoring import check_anchors
from trustchain.audit.canonical import canonical_hash
from trustchain.verifier.replay import replay


def rehash(p: dict) -> dict:
    p["hashes"] = {"policy": canonical_hash(p["policy"]), "evidence": canonical_hash(p["evidence"]),
                   "case": canonical_hash(p["case"])}
    p["package_hash"] = canonical_hash({k: v for k, v in p.items() if k != "package_hash"})
    return p


def _other_action(a):
    return "ALLOW" if a != "ALLOW" else "HOLD"


def _set(path, fn):
    def go(p):
        node = p
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = fn(node[path[-1]])
        return True
    return go


def _drop_evidence(p):
    used = [i for i, r in enumerate(p["evidence"]) if r["state"] == "used"]
    if not used:
        return False
    del p["evidence"][used[0]]
    return True


def _flip_fired(p):
    for r in p["evidence"]:
        if r["state"] == "used":
            r["fired"] = not r["fired"]
            return True
    return False


def _scale_first_used(key, factor):
    def go(p):
        for r in p["evidence"]:
            if r["state"] == "used":
                r[key] = r[key] * factor
                return True
        return False
    return go


MUTANTS = [
    ("verified", "probability p", _set(["p"], lambda v: min(0.99, v * 0.2 + 0.001))),
    ("verified", "action", _set(["action"], _other_action)),
    ("verified", "selected method", _set(["selected_method"], lambda v: "A" if v != "A" else "B")),
    ("verified", "method A probability", _set(["methods", "A", "p"], lambda v: v * 0.5)),
    ("verified", "method B probability", _set(["methods", "B", "p"], lambda v: v * 0.5)),
    ("verified", "method B lower bound", _set(["methods", "B", "lo"], lambda v: v * 0.5)),
    ("verified", "method C upper bound", _set(["methods", "C", "hi"], lambda v: v * 0.5)),
    ("verified", "method C sampled mean", _set(["methods", "C", "sampled_mean"], lambda v: v * 0.5)),
    ("verified", "method B sample count", _set(["methods", "B", "n_samples"], lambda v: 10)),
    ("verified", "method B seed", _set(["methods", "B", "seed"], lambda v: v + 1)),
    ("verified", "expected cost of an action", _set(["expected_costs", "HOLD"], lambda v: v * 0.5)),
    ("verified", "a used source's log LR", _scale_first_used("log_lr", 0.1)),
    ("verified", "a used source's sensitivity", _scale_first_used("se", 0.5)),
    ("verified", "a used source's Beta parameters", _scale_first_used("se_a", 3.0)),
    ("verified", "a fired flag", _flip_fired),
    ("verified", "drop a used evidence record", _drop_evidence),
    ("verified", "case amount", _set(["case", "amount"], lambda v: v * 10)),
    ("verified", "case prior", _set(["case", "prior"], lambda v: min(0.9, v * 5))),
    ("verified", "policy cost matrix", _set(["policy", "actions", "HOLD", "op"], lambda v: v * 0.1)),
    ("verified", "conflict mass", _set(["conflict", "mass"], lambda v: v + 0.4)),
    ("display", "confidence width", _set(["confidence", "prediction_uncertainty", "width"], lambda v: v * 0.1)),
    ("display", "evidence quality", _set(["confidence", "evidence_quality"], lambda v: 0.99)),
    ("display", "calibration note", _set(["confidence", "calibration", "note"], lambda v: "perfectly calibrated")),
]


def mutation_report(packages: list[dict], system) -> dict:
    """packages: genuine packages (>=2 for the coordinated swap). system: provides chain + snapshots for anchors."""
    rows: dict[tuple[str, str], dict] = {}

    def add(group, name, caught_replay, caught_anchor):
        r = rows.setdefault((group, name), {"group": group, "mutant": name, "applied": 0, "caught_by_replay": 0,
                                            "caught_by_anchors": 0, "survived": 0})
        r["applied"] += 1
        r["caught_by_replay"] += caught_replay
        r["caught_by_anchors"] += (not caught_replay) and caught_anchor
        r["survived"] += (not caught_replay) and not caught_anchor

    def anchored(p):
        return check_anchors(json.loads(json.dumps(p)), system.chain, system.snapshots)["ok"]

    for pkg in packages:
        for group, name, fn in MUTANTS:
            m = copy.deepcopy(pkg)
            if not fn(m):
                continue
            rehash(m)
            add(group, name, not replay(json.loads(json.dumps(m)))["ok"], not anchored(m))
    for a, b in zip(packages, packages[1:]):
        if a["package_id"] == b["package_id"]:
            continue
        swap = copy.deepcopy(b)
        swap["package_id"] = a["package_id"]               # a real, consistent package presented as another one
        rehash(swap)
        add("coordinated", "another genuine package presented under this id",
            not replay(json.loads(json.dumps(swap)))["ok"], not anchored(swap))
    out = list(rows.values())
    groups = {}
    for g in ("verified", "display", "coordinated"):
        sel = [r for r in out if r["group"] == g]
        groups[g] = {"applied": sum(r["applied"] for r in sel), "caught_by_replay": sum(r["caught_by_replay"] for r in sel),
                     "caught_by_anchors": sum(r["caught_by_anchors"] for r in sel), "survived": sum(r["survived"] for r in sel)}
    return {"rows": out, "groups": groups, "packages": len(packages)}
