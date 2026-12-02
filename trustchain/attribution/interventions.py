"""Counterfactual interventions on a decision package.

neutralize: the source had said nothing (its evidence is dropped).
correct:    the source had reported the truth (what an ideal sensor would have said).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from trustchain.core.schemas import Action, Policy
from trustchain.engine.actions import apply_conflict_guard, choose_action
from trustchain.engine.aggregation import Item, collapse_by_lineage, posterior
from trustchain.engine.conflicts import describe_conflict

NEUTRALIZE, CORRECT = "neutralize", "correct"


@dataclass(frozen=True)
class Intervention:
    source_id: str
    kind: str


def live_items(pkg: dict) -> list[Item]:
    """Informative, trusted, fresh evidence (whether or not it survived dependency collapse)."""
    items = []
    for r in pkg["evidence"]:
        if r["reason"] in ("superseded", "uninformative"):
            continue
        if r["state"] in ("used", "fetched_unused"):
            items.append(Item(r["source_id"], r["lineage"], r["fired"], r["se"], r["sp"]))
    return items


def outcome_after(pkg: dict, policy: Policy, interventions: tuple[Intervention, ...], label: Optional[int]) -> dict:
    items = live_items(pkg)
    out: list[Item] = []
    by_id = {i.kind and i.source_id: i for i in interventions}
    for it in items:
        iv = by_id.get(it.source_id)
        if iv is None:
            out.append(it)
        elif iv.kind == CORRECT and label is not None:
            out.append(Item(it.source_id, it.lineage, bool(label), it.se, it.sp))
        # NEUTRALIZE: dropped
    kept, _ = collapse_by_lineage(out)
    p = posterior(pkg["case"]["prior"], kept)
    action, _ = choose_action(p, pkg["case"]["amount"], policy)
    c = describe_conflict(kept)
    action, _ = apply_conflict_guard(action, c["mass"], c["weight"], policy)     # same rule the decision used
    return {"p": p, "action": action.value}


def is_failure(action: str, label: int) -> bool:
    """Wrong side: missed fraud (allowed/stepped-up a fraud) or over-blocked a legitimate case."""
    blocked = action in (Action.HOLD.value, Action.ESCALATE.value)
    return (label == 1 and not blocked) or (label == 0 and blocked)
