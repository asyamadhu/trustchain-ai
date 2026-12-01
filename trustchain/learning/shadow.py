"""Shadow arm: run a candidate alongside the live engine without acting on it."""
from __future__ import annotations

from trustchain.core.registry import Registry
from trustchain.core.schemas import Case, Evidence, Policy, SourceParams
from trustchain.engine.decide import decide
from trustchain.learning.decision_diff import with_params


class ShadowArm:
    def __init__(self, live: Registry, candidate: dict[str, SourceParams], policy: Policy):
        self.reg = with_params(live, candidate)
        self.policy = policy
        self.log: list[dict] = []

    def run(self, case: Case, evidence: list[Evidence], now: float, live_action: str, **kw) -> dict:
        pkg = decide(case, evidence, self.reg, self.policy, now, samples=kw.pop("samples", 200), **kw)
        rec = {"case_id": case.case_id, "live": live_action, "shadow": pkg["action"], "p_shadow": pkg["p"],
               "disagree": pkg["action"] != live_action}
        self.log.append(rec)
        return rec

    @property
    def disagreement_rate(self) -> float:
        return sum(r["disagree"] for r in self.log) / len(self.log) if self.log else 0.0
