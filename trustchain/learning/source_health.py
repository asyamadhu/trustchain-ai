"""Learn each source's sensitivity/specificity from matured labels (propensity-weighted)."""
from __future__ import annotations

from typing import Optional

from trustchain.core.registry import Registry
from trustchain.core.schemas import SourceParams
from trustchain.ledger.propensity import ipw_weight


def update_params(prm: SourceParams, fired: bool, label: int, weight: float = 1.0) -> SourceParams:
    d = prm.model_dump()
    if label == 1:
        d["se_a" if fired else "se_b"] += weight
    else:
        d["sp_a" if not fired else "sp_b"] += weight
    return SourceParams(**d)


def learn(registry: Registry, rows: list[dict], max_weight: float = 50.0) -> tuple[dict[str, SourceParams], dict]:
    """Return (new params, stats). Does not mutate the registry. Rows with zero propensity are skipped, not guessed."""
    import json

    new = {k: v.model_copy() for k, v in registry.params.items()}
    stats = {"used": 0, "skipped_no_label": 0, "skipped_not_estimable": 0}
    for r in rows:
        if r["label"] is None:
            stats["skipped_no_label"] += 1
            continue
        w = ipw_weight(r["propensity"])
        if w is None:
            stats["skipped_not_estimable"] += 1
            continue
        w = min(w, max_weight)
        fired_map: dict[str, bool] = json.loads(r["signals"]).get("fired", {})
        for sid, fired in fired_map.items():
            if sid in new:
                new[sid] = update_params(new[sid], bool(fired), int(r["label"]), w)
        stats["used"] += 1
    return new, stats


def apply(registry: Registry, params: dict[str, SourceParams]) -> None:
    registry.params = {k: v.model_copy() for k, v in params.items()}


def drift(old: SourceParams, new: SourceParams) -> Optional[dict]:
    return {"d_se": new.se_mean - old.se_mean, "d_sp": new.sp_mean - old.sp_mean}
