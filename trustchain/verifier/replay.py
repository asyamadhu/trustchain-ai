"""Independent recomputation from the decision package alone.

This package must not import trustchain.engine. It re-implements the arithmetic from the
documented formulas, so a bug in the engine cannot silently agree with itself.
"""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np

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


def sample_interval(prior, items, seed, n, lo=5.0, hi=95.0):
    """Independent re-implementation of the Beta-sampled posterior (method B/C). items: dicts with
    se_a, se_b, sp_a, sp_b, fired. Returns (mean, lo, hi, sd). Same recipe as the engine's documented one:
    one seeded generator, per item draw Se then Sp, clip, add the log likelihood ratio."""
    if not items:
        return prior, prior, prior, 0.0
    rng = np.random.default_rng(seed)
    pr = _c(prior)
    total = np.full(n, math.log(pr / (1 - pr)))
    for it in items:
        se = np.clip(rng.beta(it["se_a"], it["se_b"], n), EPS, 1 - EPS)
        sp = np.clip(rng.beta(it["sp_a"], it["sp_b"], n), EPS, 1 - EPS)
        total += np.log(se / (1 - sp)) if it["fired"] else np.log((1 - se) / sp)
    p = 1.0 / (1.0 + np.exp(-total))
    return float(p.mean()), float(np.percentile(p, lo)), float(np.percentile(p, hi)), float(p.std())


MIN_SAMPLES, MAX_SAMPLES = 100, 20000


def case_seed(case_id: str) -> int:
    """Seed rule of the documented method: first 8 hex digits of sha256(case_id). Derived here, never read
    from the package, so a forger cannot choose a convenient random stream."""
    return int(hashlib.sha256(case_id.encode()).hexdigest()[:8], 16)


def _check_sampled(name, claim, case_id, prior, items, chk, mean_key="p"):
    """Recompute method B or C. Fail closed: a package without usable sampling fields is invalid.
    Exact match is required on the same numpy version. On a different version the random stream may
    differ, so fall back to a Monte Carlo band (6 sigma of the difference of two means) and nothing wider."""
    n = claim.get("n_samples")
    if not isinstance(n, int) or isinstance(n, bool) or not MIN_SAMPLES <= n <= MAX_SAMPLES:
        chk(name + "_interval", False, f"n_samples missing or outside [{MIN_SAMPLES}, {MAX_SAMPLES}]: {n!r}")
        return None
    seed = case_seed(case_id)
    if claim.get("seed") != seed:
        chk(name + "_interval", False, f"seed {claim.get('seed')!r} is not the one derived from the case id")
        return None
    m, lo, hi, sd = sample_interval(prior, items, seed, n)
    same = claim.get("numpy") == np.__version__
    tol = 1e-9 if same else max(1e-9, 6.0 * math.sqrt(2.0) * sd / math.sqrt(n))
    ok = (abs(m - claim[mean_key]) <= tol and abs(lo - claim["lo"]) <= tol * (1 if same else 3)
          and abs(hi - claim["hi"]) <= tol * (1 if same else 3))
    chk(name + "_interval", ok, f"recomputed p={m:.6f} [{lo:.6f}, {hi:.6f}] "
        f"({'exact' if same else 'MC band'}; numpy {np.__version__})")
    return m


def final_action(p, amount, policy, logs):
    """Cost-matrix action, then the conflict guard from the policy (same rule as the engine).
    logs: log likelihood ratios of the evidence that was kept. Returns (action, cost_optimal_action, triggered)."""
    cost_act, _ = best(p, amount, policy)
    pos = sum(v for v in logs if v > 0)
    neg = -sum(v for v in logs if v < 0)
    mass = 2.0 * min(pos, neg) / (pos + neg) if pos + neg > 0 else 0.0
    act, triggered = guarded(cost_act, mass, pos + neg, policy.get("conflict_guard"))
    return act, cost_act, triggered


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

    chk("evidence_log_lr", all(abs(r["log_lr"] - llr(r["se"], r["sp"], r["fired"])) < TOL for r in pkg["evidence"]
                               if r.get("log_lr") is not None and r["state"] in ("used", "fetched_unused")),
        "each record's stated log likelihood ratio equals the one recomputed from its Se, Sp and fired flag")
    chk("selected_method_is_policy", pkg["selected_method"] == pkg["policy"]["default_method"],
        f"policy selects {pkg['policy']['default_method']}")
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

    live_items = [dict(se_a=r["se_a"], se_b=r["se_b"], sp_a=r["sp_a"], sp_b=r["sp_b"], fired=r["fired"]) for r in live]
    p_b = _check_sampled("method_B", pkg["methods"]["B"], case["case_id"], case["prior"], live_items, chk)
    kept_items = [dict(se_a=r["se_a"], se_b=r["se_b"], sp_a=r["sp_a"], sp_b=r["sp_b"], fired=r["fired"])
                  for lin in sorted(best_by_lineage) for r in live if r["source_id"] == best_by_lineage[lin][0]]
    _check_sampled("method_C", pkg["methods"]["C"], case["case_id"], case["prior"], kept_items, chk, mean_key="sampled_mean")

    sel = pkg["selected_method"]
    p_b_used = p_b if p_b is not None else float("nan")      # the failed check above already marks the package invalid
    p_sel = {"A": p_a, "C": p_c, "B": p_b_used}[sel]
    chk("selected_probability", abs(p_sel - pkg["p"]) < TOL)
    cost_act, c = best(pkg["p"], case["amount"], pkg["policy"])
    logs_k = [v for _, v in best_by_lineage.values()]
    pos = sum(v for v in logs_k if v > 0)
    neg = -sum(v for v in logs_k if v < 0)
    mass = 2.0 * min(pos, neg) / (pos + neg) if pos + neg > 0 else 0.0
    cw = pkg["conflict"].get("weight")          # v1 packages predate the weight field
    chk("conflict_mass", abs(mass - pkg["conflict"]["mass"]) < TOL and (cw is None or abs(pos + neg - cw) < TOL),
        f"recomputed mass {mass:.6f}")
    act, triggered = guarded(cost_act, mass, pos + neg, pkg["policy"].get("conflict_guard"))
    g = pkg.get("guard", {})
    chk("conflict_guard", g.get("triggered", False) == triggered and g.get("final_action", act) == act,
        f"guard {'raised' if triggered else 'did not raise'} {cost_act} to {act}")
    chk("action", act == pkg["action"], f"recomputed {act}")
    chk("expected_costs", all(abs(c[a] - pkg["expected_costs"][a]) < 1e-7 for a in ORDER))
    return {"ok": all(x["ok"] for x in checks), "checks": checks, "recomputed": {"p": p_sel, "action": act, "cost_optimal_action": cost_act}}
