from trustchain.audit.checkpoints import Signer, make_checkpoint, verify_against_chain, verify_signature
from trustchain.audit.hash_chain import HashChain
from trustchain.audit.merkle import merkle_proof, merkle_root, verify_proof


def test_merkle_proofs():
    leaves = [f"{i:064x}" for i in range(1, 8)]
    root = merkle_root(leaves)
    for i, leaf in enumerate(leaves):
        assert verify_proof(leaf, merkle_proof(leaves, i), root)
    assert not verify_proof(leaves[0], merkle_proof(leaves, 1), root)


def test_checkpoint_roundtrip(db, tmp_path):
    chain = HashChain(db)
    for i in range(5):
        chain.append("decision", {"i": i}, float(i))
    signer = Signer.load_or_create(tmp_path / "k")
    cp = make_checkpoint(chain, signer, ts=9.0)
    assert verify_signature(cp)
    assert verify_against_chain(cp, chain)[0]
    # key persists
    assert Signer.load_or_create(tmp_path / "k").public_hex == signer.public_hex
    cp2 = dict(cp, seq=cp["seq"] + 1)
    assert not verify_signature(cp2)
