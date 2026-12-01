"""Decision diff: preview what a candidate parameter set would have done differently.

Exact where the true label is known; propensity-weighted (IPS) as a population estimate;
cases that cannot be evaluated are reported separately and never silently counted.
"""
from __future__ import annotations

import json
from typing import Iterable

from trustchain.core.registry import Registry
from trustchain.core.schemas import Case, Evidence, Policy, SourceParams
from trustchain.engine.decide import decide
from trustchain.ledger.propensity import ipw_weight


def realised_cost(action: str, label: int, amount: float, policy: Policy) -> float:
    c = policy.actions[action]
    return c["op"] + label * c["leak"] * amount + (1 - label) * c["friction"] * amount


def redecide(row: dict, registry: Registry, policy: Policy, samples: int = 0) -> dict:
    sig = json.loads(row["signals"])
    case = Case(case_id=row["case_id"], amount=row["amount"], prior=sig["prior"], created_at=row["decided_at"])
    t = row["decided_at"]
    evs = [Evidence(source_id=s, fired=bool(f), observed_at=t - 1.0) for s, f in sig.get("fired", {}).items()
           if s in registry.specs]
    return decide(case, evs, registry, policy, t, samples=max(samples, 1))


def with_params(registry: Registry, params: dict[str, SourceParams]) -> Registry:
    r = registry.copy()
    r.params = {k: v.model_copy() for k, v in params.items()}
    return r


def decision_diff(rows: Iterable[dict], reg_a: Registry, reg_b: Registry, policy: Policy) -> dict:
    flips, exact_delta, ips_delta = [], 0.0, 0.0
    n = revealed_flips = unknown_flips = not_estimable = 0
    for r in rows:
        n += 1
        a = redecide(r, reg_a, policy)["action"]
        b = redecide(r, reg_b, policy)["action"]
        flip = a != b
        w = ipw_weight(r["propensity"])
        label = r["label"]
        if flip:
            rec = {"case_id": r["case_id"], "from": a, "to": b, "label": label}
            flips.append(rec)
            if label is None:
                unknown_flips += 1
            else:
                revealed_flips += 1
                rec["cost_delta"] = realised_cost(b, label, r["amount"], policy) - realised_cost(a, label, r["amount"], policy)
                exact_delta += rec["cost_delta"]
        if label is not None:
            if w is None:
                not_estimable += 1
            elif flip:
                ips_delta += w * (realised_cost(b, label, r["amount"], policy) - realised_cost(a, label, r["amount"], policy))
    return {
        "cases": n, "flips": len(flips), "flip_rate": (len(flips) / n) if n else 0.0,
        "revealed_flips": revealed_flips, "exact_cost_delta_on_revealed": exact_delta,
        "ips_cost_delta_population_estimate": ips_delta,
        "unknown_label_flips": unknown_flips, "not_estimable_cases": not_estimable,
        "flip_details": flips[:200],
        "note": "Negative cost delta = candidate is cheaper. Unknown-label flips are not counted in any total.",
    }
