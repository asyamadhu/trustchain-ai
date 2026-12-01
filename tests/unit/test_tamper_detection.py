import json

from trustchain.audit.checkpoints import Signer, make_checkpoint, verify_against_chain
from trustchain.audit.hash_chain import HashChain


def build(db, n=6):
    chain = HashChain(db)
    for i in range(n):
        chain.append("decision", {"i": i, "p": 0.1 * i}, float(i))
    return chain


def test_clean_chain_verifies(db):
    assert build(db).verify().ok


def test_edit_detected(db):
    chain = build(db)
    db.execute("UPDATE chain SET payload=? WHERE seq=3", (json.dumps({"i": 3, "p": 0.0}),))
    r = chain.verify()
    assert not r.ok and r.first_bad_seq == 3


def test_edit_with_recomputed_payload_hash_still_detected(db):
    from trustchain.audit.canonical import canonical_hash
    chain = build(db)
    forged = {"i": 3, "p": 0.0}
    db.execute("UPDATE chain SET payload=?, payload_hash=? WHERE seq=3", (json.dumps(forged), canonical_hash(forged)))
    assert not chain.verify().ok  # entry hash and later links no longer match


def test_deletion_detected(db):
    chain = build(db)
    db.execute("DELETE FROM chain WHERE seq=3")
    assert not chain.verify().ok


def test_checkpoint_catches_full_rewrite_and_truncation(db, tmp_path):
    chain = build(db)
    cp = make_checkpoint(chain, Signer.load_or_create(tmp_path / "k"), ts=1.0)
    # truncation
    db.execute("DELETE FROM chain WHERE seq>4")
    assert not verify_against_chain(cp, chain)[0]


def test_checkpoint_catches_consistent_rewrite(db, tmp_path):
    chain = build(db)
    cp = make_checkpoint(chain, Signer.load_or_create(tmp_path / "k"), ts=1.0)
    # attacker rebuilds a perfectly self-consistent chain with different content
    db.execute("DELETE FROM chain")
    other = HashChain(db)
    for i in range(6):
        other.append("decision", {"i": i, "p": 0.99}, float(i))
    assert other.verify().ok
    ok, why = verify_against_chain(cp, other)
    assert not ok and "rewritten" in why
