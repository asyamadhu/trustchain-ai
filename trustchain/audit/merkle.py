"""Merkle tree over hex digests. Odd levels duplicate the last node."""
from __future__ import annotations

from trustchain.audit.canonical import sha256_hex


def _pair(a: str, b: str) -> str:
    return sha256_hex(bytes.fromhex(a) + bytes.fromhex(b))


def merkle_root(leaves: list[str]) -> str:
    if not leaves:
        return sha256_hex(b"")
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def merkle_proof(leaves: list[str], index: int) -> list[tuple[str, str]]:
    """Return [(sibling_hash, 'L'|'R')] from leaf to root."""
    if not 0 <= index < len(leaves):
        raise IndexError("leaf index out of range")
    proof: list[tuple[str, str]] = []
    level = list(leaves)
    idx = index
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        sib = idx ^ 1
        proof.append((level[sib], "L" if sib < idx else "R"))
        level = [_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        idx //= 2
    return proof


def verify_proof(leaf: str, proof: list[tuple[str, str]], root: str) -> bool:
    h = leaf
    for sib, side in proof:
        h = _pair(sib, h) if side == "L" else _pair(h, sib)
    return h == root
