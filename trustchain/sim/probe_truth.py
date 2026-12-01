"""Adapter: world.probe as the callable the runtime expects."""
from __future__ import annotations

import numpy as np

from trustchain.sim.sources import SimWorld


def make_probe_fn(world: SimWorld, rng: np.random.Generator):
    def fn(source_id: str, truth: int, now: float):
        return world.probe(source_id, truth, now, rng)
    return fn
