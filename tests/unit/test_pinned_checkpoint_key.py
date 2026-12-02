import json
from pathlib import Path

from tests.conftest import ev, make_case
from trustchain.audit.checkpoints import Signer, make_checkpoint
from trustchain.runtime import System


def test_checkpoint_signed_with_an_attackers_key_is_rejected(tmp_path):
    s = System(key_path=str(tmp_path / "k"), checkpoint_dir=str(tmp_path / "cp"), samples=100)
    s.decide_case(make_case("pk1"), [ev("consortium_alert", True)], 100.0)
    s.checkpoint()
    assert all(c["ok"] for c in s.integrity()["checkpoints"])
    # attacker rewrites history is not needed: they just replace the checkpoint with one signed by their own key
    evil = Signer.load_or_create(str(tmp_path / "evil"))
    forged = make_checkpoint(s.chain, evil)
    assert forged["public_key"] == evil.public_hex                      # the file vouches for itself...
    for f in Path(tmp_path / "cp").glob("*"):
        f.unlink()
    (tmp_path / "cp" / "checkpoint_forged.json").write_text(json.dumps(forged))
    rep = s.integrity()
    assert rep["key_pinned"] and not all(c["ok"] for c in rep["checkpoints"])   # ...but the pinned key does not


def test_environment_pin_overrides_the_local_key(tmp_path, monkeypatch):
    s = System(key_path=str(tmp_path / "k"), checkpoint_dir=str(tmp_path / "cp"), samples=100)
    s.decide_case(make_case("pk2"), [], 100.0)
    s.checkpoint()
    monkeypatch.setenv("CHECKPOINT_PUBKEY", Signer.load_or_create(str(tmp_path / "other")).public_hex)
    assert not all(c["ok"] for c in s.integrity()["checkpoints"])


def test_without_any_pin_the_report_says_so(tmp_path):
    s = System(checkpoint_dir=str(tmp_path / "cp"), samples=100)        # no signer, no env pin
    rep = s.integrity()
    assert rep["key_pinned"] is False
