"""Configuration loading."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from trustchain.core.errors import ConfigError
from trustchain.core.schemas import Policy, SourceSpec

ROOT = Path(__file__).resolve().parents[2]


def load_yaml(path: str | Path) -> dict:
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except FileNotFoundError as e:
        raise ConfigError(f"missing config file: {p}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"config file is empty or not a mapping: {p}")
    return data


def load_default() -> dict:
    return load_yaml("configs/default.yaml")


def load_sources(path: str | Path = "configs/sources.yaml") -> list[SourceSpec]:
    data = load_yaml(path)
    return [SourceSpec(**s) for s in data["sources"]]


def load_policy(path: str | Path = "configs/policy_v1.yaml") -> Policy:
    data = load_yaml(path)
    pol = Policy(**data)
    for name in ("ALLOW", "STEP_UP", "HOLD", "ESCALATE"):
        if name not in pol.actions:
            raise ConfigError(f"policy missing action {name}")
        for k in ("op", "leak", "friction"):
            if k not in pol.actions[name]:
                raise ConfigError(f"policy action {name} missing {k}")
    return pol


@dataclass
class Settings:
    db_path: str = "data/trustchain.db"
    checkpoint_dir: str = "checkpoints"
    signing_key_path: str = "keys/ed25519.key"
    seed: int = 20261201
    merkle_batch_size: int = 50

    @staticmethod
    def from_env() -> "Settings":
        _load_dotenv()
        d = Settings()
        g = os.environ.get
        return Settings(
            db_path=g("DB_PATH", d.db_path),
            checkpoint_dir=g("CHECKPOINT_DIR", d.checkpoint_dir),
            signing_key_path=g("SIGNING_KEY_PATH", d.signing_key_path),
            seed=int(g("RANDOM_SEED", d.seed)),
            merkle_batch_size=int(g("MERKLE_BATCH_SIZE", d.merkle_batch_size)),
        )


def _load_dotenv(path: str | Path = ROOT / ".env") -> None:
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())
