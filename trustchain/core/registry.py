"""Source registry: specs, current Beta parameters and trust states."""
from __future__ import annotations

import copy

from trustchain.core.errors import ConfigError
from trustchain.core.schemas import SourceParams, SourceSpec, TrustState


class Registry:
    def __init__(self, specs: list[SourceSpec]):
        ids = [s.id for s in specs]
        if len(set(ids)) != len(ids):
            raise ConfigError("duplicate source ids in registry")
        self.specs: dict[str, SourceSpec] = {s.id: s for s in specs}
        self.params: dict[str, SourceParams] = {s.id: self.prior_params(s) for s in specs}
        self.trust: dict[str, TrustState] = {s.id: TrustState.TRUSTED for s in specs}

    @staticmethod
    def prior_params(s: SourceSpec) -> SourceParams:
        n = s.strength
        return SourceParams(se_a=s.se * n, se_b=(1 - s.se) * n, sp_a=s.sp * n, sp_b=(1 - s.sp) * n)

    def ids(self) -> list[str]:
        return sorted(self.specs)

    def lineage(self, source_id: str) -> str:
        return self.specs[source_id].lineage

    def snapshot_params(self) -> dict[str, dict]:
        return {k: v.model_dump() for k, v in sorted(self.params.items())}

    def load_params(self, snap: dict[str, dict]) -> None:
        for k, v in snap.items():
            if k in self.specs:
                self.params[k] = SourceParams(**v)

    def copy(self) -> "Registry":
        return copy.deepcopy(self)
