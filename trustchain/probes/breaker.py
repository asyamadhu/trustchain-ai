"""Per-source trust circuit breaker: TRUSTED -> QUARANTINED -> RETESTING -> TRUSTED (with hysteresis)."""
from __future__ import annotations

from trustchain.core.registry import Registry
from trustchain.core.schemas import TrustState
from trustchain.probes.health import ProbeHealth


class Breaker:
    def __init__(self, registry: Registry, health: ProbeHealth, cfg: dict, label_health=None, label_cfg=None):
        self.reg, self.health = registry, health
        self.label_health = label_health
        self.label_cfg = label_cfg or {}
        self.trip = cfg["trip_posterior"]
        self.restore = cfg["restore_posterior"]
        self.cooldown = cfg["cooldown_s"]
        self.min_probes = cfg["min_probes"]
        self.confirm = cfg.get("confirm_rounds", 1)
        self.streak: dict[str, int] = {}
        self.max_cooldown = cfg.get("max_cooldown_s", 86400.0)
        self.since: dict[str, float] = {}
        self.failed_retests: dict[str, int] = {}
        self.events: list[dict] = []

    def _move(self, sid: str, to: TrustState, now: float, why: dict) -> None:
        frm = self.reg.trust[sid]
        self.reg.trust[sid] = to
        self.since[sid] = now
        self.events.append({"t": now, "source_id": sid, "from": frm.value, "to": to.value, **why})

    def evaluate(self, sid: str, now: float) -> TrustState:
        state = self.reg.trust[sid]
        h = self.health.p_below_floor(sid, now)
        why = {"p_any_below": h["p_any_below"], "se_mean": h["se_mean"], "sp_mean": h["sp_mean"], "n": h["n"]}
        if state == TrustState.TRUSTED:
            over = h["n"] >= self.min_probes and h["p_any_below"] > self.trip
            if not over and self.label_health is not None:
                lh = self.label_health.p_below_floor(sid, now)
                if lh["n"] >= self.label_cfg.get("min_n", 15) and lh["p_any_below"] > self.label_cfg.get("trip_posterior", self.trip):
                    over = True
                    why = {"p_any_below": lh["p_any_below"], "se_mean": lh["se_mean"], "sp_mean": lh["sp_mean"],
                           "n": lh["n"], "channel": "labels"}
            self.streak[sid] = self.streak.get(sid, 0) + 1 if over else 0
            if self.streak[sid] >= self.confirm:
                self.streak[sid] = 0
                self._move(sid, TrustState.QUARANTINED, now, why)
        elif state == TrustState.QUARANTINED:
            wait = min(self.cooldown * (2 ** self.failed_retests.get(sid, 0)), self.max_cooldown)
            if now - self.since[sid] >= wait:
                self.health.reset(sid)          # judge the source on fresh probes only
                if self.label_health is not None:
                    self.label_health.reset(sid)
                self._move(sid, TrustState.RETESTING, now, {"note": "cooldown elapsed"})
        else:  # RETESTING
            if h["n"] >= self.min_probes:
                if h["p_any_below"] < self.restore:
                    self.failed_retests[sid] = 0
                    self._move(sid, TrustState.TRUSTED, now, why)
                elif h["p_any_below"] > self.trip:
                    self.failed_retests[sid] = self.failed_retests.get(sid, 0) + 1
                    self._move(sid, TrustState.QUARANTINED, now, why)
        return self.reg.trust[sid]

    def evaluate_all(self, now: float) -> None:
        for sid in self.reg.ids():
            self.evaluate(sid, now)
