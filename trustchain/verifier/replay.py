"""Independent recomputation from the decision package alone.

This package must not import trustchain.engine. It re-implements the arithmetic from the
documented formulas, so a bug in the engine cannot silently agree with itself.
"""
from __future__ import annotations

import hashlib
import json
import math

TOL = 1e-9
EPS = 1e-6
ORDER = ["ALLOW", "STEP_UP", "HOLD", "ESCALATE"]


def chash(obj) -> str:
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(s.encode()).hexdigest()


def _c(x):
    return min(max(x, EPS), 1 - EPS)


def llr(se, sp, fired):
    se, sp = _c(se), _c(sp)
    return math.log(se / (1 - sp)) if fired else math.log((1 - se) / sp)


def post(prior, logs):
    z = math.log(_c(prior) / (1 - _c(prior))) + sum(logs)
    return 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))


def costs(p, amount, policy):
    out = {}
    for a in ORDER:
        c = policy["actions"][a]
        out[a] = c["op"] + p * c["leak"] * amount + (1 - p) * c["friction"] * amount
    return out


def best(p, amount, policy):
    c = costs(p, amount, policy)
    return min(ORDER, key=lambda a: (round(c[a], 12), ORDER.index(a))), c


def guarded(action, mass, weight, g):
    """Conflict guard, re-implemented from the policy block (same rule as the engine)."""
    if not g:
        return action, False
    active = round(mass, 9) >= g["threshold"] and round(weight, 9) >= g["min_weight"]
    if active and ORDER.index(action) < ORDER.index(g["min_action"]):
        return g["min_action"], True
    return action, False


def _expected_state(rec, decided_at, tol=1.0):
    """Recompute the rejection rules from the record itself."""
    if rec["trust"] != "trusted":
        return "fetched_rejected", "source_not_trusted"
    if rec["observed_at"] > decided_at + tol:
        return "fetched_rejected", "future_evidence"
    if decided_at - rec["observed_at"] > rec["max_age_s"]:
        return "fetched_rejected", "stale"
    return None, None


def replay(pkg: dict) -> dict:
    checks: list[dict] = []

    def chk(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    body = {k: v for k, v in pkg.items() if k != "package_hash"}
    chk("package_hash", chash(body) == pkg.get("package_hash"), "hash of package contents")
    h = pkg["hashes"]
    chk("policy_hash", chash(pkg["policy"]) == h["policy"])
    chk("evidence_hash", chash(pkg["evidence"]) == h["evidence"])
    chk("case_hash", chash(pkg["case"]) == h["case"])

    now = pkg["decided_at"]
    case = pkg["case"]
    live = []
    rule_ok = True
    for r in pkg["evidence"]:
        if r["reason"] == "superseded":
            continue
        st, why = _expected_state(r, now)
        if st is not None:
            if r["state"] != st or r["reason"] != why:
                rule_ok = False
            continue
        if r["state"] in ("used", "fetched_unused") and r["reason"] != "uninformative":
            live.append(r)
        elif r["reason"] != "uninformative":
            rule_ok = False
    chk("rejection_rules", rule_ok, "stale/future/untrusted evidence handled by the stated rules")

    logs_a = [llr(r["se"], r["sp"], r["fired"]) for r in live]
    p_a = post(case["prior"], logs_a)
    chk("method_A", abs(p_a - pkg["methods"]["A"]["p"]) < TOL, f"recomputed {p_a:.6f}")

    best_by_lineage = {}
    for r in sorted(live, key=lambda x: x["source_id"]):
        v = llr(r["se"], r["sp"], r["fired"])
        cur = best_by_lineage.get(r["lineage"])
        if cur is None or abs(v) > abs(cur[1]) + 1e-12:
            best_by_lineage[r["lineage"]] = (r["source_id"], v)
    p_c = post(case["prior"], [v for _, v in best_by_lineage.values()])
    chk("method_C", abs(p_c - pkg["methods"]["C"]["p"]) < TOL, f"recomputed {p_c:.6f}")
    kept = {sid for sid, _ in best_by_lineage.values()}
    claimed_used = {r["source_id"] for r in pkg["evidence"] if r["state"] == "used"}
    chk("used_set", kept == claimed_used, "set of evidence marked as used")

    sel = pkg["selected_method"]
    p_sel = {"A": p_a, "C": p_c, "B": pkg["methods"]["B"]["p"]}[sel]
    chk("selected_probability", abs(p_sel - pkg["p"]) < TOL)
    cost_act, c = best(pkg["p"], case["amount"], pkg["policy"])
    logs_k = [v for _, v in best_by_lineage.values()]
    pos = sum(v for v in logs_k if v > 0)
    neg = -sum(v for v in logs_k if v < 0)
    mass = 2.0 * min(pos, neg) / (pos + neg) if pos + neg > 0 else 0.0
    chk("conflict_mass", abs(mass - pkg["conflict"]["mass"]) < TOL and abs(pos + neg - pkg["conflict"]["weight"]) < TOL,
        f"recomputed mass {mass:.6f}")
    act, triggered = guarded(cost_act, mass, pos + neg, pkg["policy"].get("conflict_guard"))
    g = pkg.get("guard", {})
    chk("conflict_guard", g.get("triggered", False) == triggered and g.get("final_action", act) == act,
        f"guard {'raised' if triggered else 'did not raise'} {cost_act} to {act}")
    chk("action", act == pkg["action"], f"recomputed {act}")
    chk("expected_costs", all(abs(c[a] - pkg["expected_costs"][a]) < 1e-7 for a in ORDER))
    return {"ok": all(x["ok"] for x in checks), "checks": checks, "recomputed": {"p": p_sel, "action": act, "cost_optimal_action": cost_act}}
