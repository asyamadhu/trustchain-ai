"""Update gate: a candidate must beat the current parameters on held-out matured cases."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from trustchain.core.registry import Registry
from trustchain.core.schemas import Policy, SourceParams
from trustchain.learning.decision_diff import realised_cost, redecide, with_params
from trustchain.learning.feedback_validation import validate_update
from trustchain.ledger.propensity import ipw_weight


@dataclass
class GateResult:
    accepted: bool
    reasons: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def _score(rows: list[dict], reg: Registry, policy: Policy) -> tuple[float, float, int]:
    tw = ll = cost = 0.0
    n = 0
    for r in rows:
        w = ipw_weight(r["propensity"])
        if r["label"] is None or w is None:
            continue
        w = min(w, 50.0)
        pkg = redecide(r, reg, policy)
        p = min(max(pkg["p"], 1e-9), 1 - 1e-9)
        y = int(r["label"])
        ll += -w * (y * math.log(p) + (1 - y) * math.log(1 - p))
        cost += w * realised_cost(pkg["action"], y, r["amount"], policy)
        tw += w
        n += 1
    return (ll / tw, cost / tw, n) if tw else (float("nan"), float("nan"), 0)


def evaluate_gate(registry: Registry, candidate: dict[str, SourceParams], held_out: list[dict],
                  policy: Policy, cfg: dict) -> GateResult:
    g = cfg["gate"]
    reasons: list[str] = []
    issues = validate_update(registry.params, candidate)
    if issues:
        reasons.append(f"update_validation: {len(issues)} issue(s), e.g. {issues[0]}")
    ll0, c0, n0 = _score(held_out, registry, policy)
    ll1, c1, n1 = _score(held_out, with_params(registry, candidate), policy)
    metrics = {"n": n0, "logloss_current": ll0, "logloss_candidate": ll1, "cost_current": c0, "cost_candidate": c1}
    if n0 < g["min_replay_cases"]:
        reasons.append(f"insufficient_replay_cases: {n0} < {g['min_replay_cases']}")
    else:
        if ll1 > ll0 + g["max_logloss_regression"]:
            reasons.append("logloss_regressed")
        if c1 > c0 + g["max_cost_regression"] + 1e-12:
            reasons.append("expected_cost_regressed")
    return GateResult(not reasons, reasons, metrics)
