"""Shared application state."""
from __future__ import annotations

import threading
from typing import Optional

from trustchain.core.config import Settings
from trustchain.runtime import System


class State:
    def __init__(self):
        self.lock = threading.RLock()
        self.system: Optional[System] = None
        self.demo: dict = {}

    def get(self) -> System:
        with self.lock:
            if self.system is None:
                s = Settings.from_env()
                self.system = System(settings=s, db_path=s.db_path, key_path=s.signing_key_path,
                                     checkpoint_dir=s.checkpoint_dir)
            return self.system

    def replace(self, system: System, demo: Optional[dict] = None) -> None:
        with self.lock:
            self.system = system
            self.demo = demo or {}


state = State()


def get_system() -> System:
    return state.get()
