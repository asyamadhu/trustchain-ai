"""Value of information: is fetching one more source worth its cost?"""
from __future__ import annotations

from trustchain.core.schemas import Policy
from trustchain.engine.actions import expected_costs
from trustchain.engine.aggregation import clip, lr_negative, lr_positive, logit, sigmoid


def _min_cost(p: float, amount: float, policy: Policy) -> float:
    return min(expected_costs(p, amount, policy).values())


def value_of_information(p: float, amount: float, se: float, sp: float, acquisition_cost: float,
                         policy: Policy) -> dict:
    """Expected cost reduction from observing one independent binary source, net of its cost."""
    se, sp = clip(se), clip(sp)
    p_fire = p * se + (1 - p) * (1 - sp)
    post_fire = sigmoid(logit(p) + __import__("math").log(lr_positive(se, sp)))
    post_quiet = sigmoid(logit(p) + __import__("math").log(lr_negative(se, sp)))
    now = _min_cost(p, amount, policy)
    after = p_fire * _min_cost(post_fire, amount, policy) + (1 - p_fire) * _min_cost(post_quiet, amount, policy)
    gross = max(now - after, 0.0)
    return {"gross": gross, "net": gross - acquisition_cost, "fetch": gross - acquisition_cost > 1e-12}
