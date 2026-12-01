"""Cost-matrix action choice. cost(a) = op + p*leak*amount + (1-p)*friction*amount."""
from __future__ import annotations

from trustchain.core.schemas import ACTION_ORDER, Action, Policy


def expected_costs(p: float, amount: float, policy: Policy) -> dict[str, float]:
    out = {}
    for a in ACTION_ORDER:
        c = policy.actions[a.value]
        out[a.value] = c["op"] + p * c["leak"] * amount + (1.0 - p) * c["friction"] * amount
    return out


def choose_action(p: float, amount: float, policy: Policy) -> tuple[Action, dict[str, float]]:
    costs = expected_costs(p, amount, policy)
    best = min(ACTION_ORDER, key=lambda a: (round(costs[a.value], 12), ACTION_ORDER.index(a)))
    return best, costs


def apply_conflict_guard(action: Action, mass: float, weight: float, policy: Policy) -> tuple[Action, dict]:
    """Raise a too-lenient action to the policy floor when the kept evidence conflicts strongly.

    The cost-matrix choice trusts the posterior. Strongly opposed evidence is the situation where the
    independence model is least trustworthy, so the guard refuses to ALLOW (or whatever is below
    min_action) there. The verifier re-implements this rule from the package's own policy block.
    """
    g = policy.conflict_guard
    if not g:
        return action, {"enabled": False, "triggered": False}
    floor = Action(g["min_action"])
    active = round(mass, 9) >= g["threshold"] and round(weight, 9) >= g["min_weight"]
    triggered = active and ACTION_ORDER.index(action) < ACTION_ORDER.index(floor)
    final = floor if triggered else action
    return final, {"enabled": True, "triggered": triggered, "threshold": g["threshold"],
                   "min_weight": g["min_weight"], "min_action": floor.value, "mass": mass,
                   "weight": weight, "cost_optimal_action": action.value, "final_action": final.value}
