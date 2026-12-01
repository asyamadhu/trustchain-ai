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
