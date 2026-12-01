"""Clocks. Everything takes time as a float number of seconds so simulations are deterministic."""
import time


class Clock:
    def now(self) -> float:
        return time.time()


class SimClock(Clock):
    def __init__(self, start: float = 0.0):
        self._t = float(start)

    def now(self) -> float:
        return self._t

    def set(self, t: float) -> None:
        self._t = float(t)

    def advance(self, dt: float) -> float:
        self._t += float(dt)
        return self._t
