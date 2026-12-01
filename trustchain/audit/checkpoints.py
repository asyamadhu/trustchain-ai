"""Signed checkpoints. Publish them somewhere the operator cannot rewrite (a second host, a git tag)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from trustchain.audit.canonical import canonical_json
from trustchain.audit.hash_chain import HashChain
from trustchain.audit.merkle import merkle_root


class Signer:
    def __init__(self, key: Ed25519PrivateKey):
        self._key = key

    @staticmethod
    def load_or_create(path: str | Path) -> "Signer":
        p = Path(path)
        if p.exists():
            raw = bytes.fromhex(p.read_text().strip())
            return Signer(Ed25519PrivateKey.from_private_bytes(raw))
        p.parent.mkdir(parents=True, exist_ok=True)
        key = Ed25519PrivateKey.generate()
        raw = key.private_bytes(
            serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
        )
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(raw.hex())
        return Signer(key)

    @property
    def public_hex(self) -> str:
        return self._key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        ).hex()

    def sign(self, message: str) -> str:
        return self._key.sign(message.encode("utf-8")).hex()


def _body(cp: dict) -> str:
    return canonical_json({k: cp[k] for k in ("seq", "head_hash", "merkle_root", "ts")})


def make_checkpoint(chain: HashChain, signer: Signer, ts: Optional[float] = None) -> dict:
    seq, head = chain.head()
    leaves = [e["entry_hash"] for e in chain.entries(1, seq)]
    cp = {"seq": seq, "head_hash": head, "merkle_root": merkle_root(leaves),
          "ts": time.time() if ts is None else ts}
    cp["signature"] = signer.sign(_body(cp))
    cp["public_key"] = signer.public_hex
    return cp


def verify_signature(cp: dict, public_hex: Optional[str] = None) -> bool:
    pub = public_hex or cp.get("public_key", "")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub)).verify(
            bytes.fromhex(cp["signature"]), _body(cp).encode("utf-8")
        )
        return True
    except (InvalidSignature, ValueError, KeyError):
        return False


def verify_against_chain(cp: dict, chain: HashChain, public_hex: Optional[str] = None) -> tuple[bool, str]:
    """Check signature, then that the chain still contains exactly what the checkpoint committed to."""
    if not verify_signature(cp, public_hex):
        return False, "bad signature"
    head_seq, _ = chain.head()
    if head_seq < cp["seq"]:
        return False, f"chain truncated: checkpoint covers {cp['seq']} entries, chain has {head_seq}"
    ents = chain.entries(1, cp["seq"])
    if merkle_root([e["entry_hash"] for e in ents]) != cp["merkle_root"]:
        return False, "history rewritten: merkle root differs from checkpoint"
    if cp["seq"] and ents[-1]["entry_hash"] != cp["head_hash"]:
        return False, "head hash differs from checkpoint"
    return True, "ok"


def save_checkpoint(cp: dict, directory: str | Path) -> Path:
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"checkpoint_{cp['seq']:09d}.json"
    path.write_text(json.dumps(cp, indent=2, sort_keys=True))
    return path


def load_checkpoints(directory: str | Path) -> list[dict]:
    d = Path(directory)
    if not d.exists():
        return []
    return [json.loads(p.read_text()) for p in sorted(d.glob("checkpoint_*.json"))]
