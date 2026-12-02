"""HTTP round trip: decide -> verify -> outcome -> attribute -> integrity."""
import pytest
from fastapi.testclient import TestClient

from trustchain.api.app import create_app
from trustchain.api.deps import state
from trustchain.runtime import System


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-admin")
    monkeypatch.setenv("ALLOW_CLIENT_INPUTS", "1")
    state.replace(System(key_path=str(tmp_path / "k"), checkpoint_dir=str(tmp_path / "cp"), samples=100))
    yield TestClient(create_app(), headers={"X-Admin-Token": "test-admin"})
    state.replace(None)  # type: ignore[arg-type]
    state.system = None


def decide(client, cid="t1", **kw):
    body = {"case_id": cid, "amount": 800, "prior": 0.05, "now": 1000.0,
            "evidence": [{"source_id": "consortium_alert", "raw": 0.2, "observed_at": 990.0},
                         {"source_id": "device_risk", "raw": 0.9, "observed_at": 990.0}]}
    body.update(kw)
    return client.post("/api/decide", json=body)


def test_decide_and_verify(client):
    r = decide(client)
    assert r.status_code == 200, r.text
    pkg = r.json()["package"]
    assert pkg["action"] in ("ALLOW", "STEP_UP", "HOLD", "ESCALATE")
    v = client.post(f"/api/verify/{pkg['package_id']}").json()
    assert v["ok"] and v["ablation"]["rows"]


def test_bad_input_is_rejected_cleanly(client):
    assert client.post("/api/decide", json={"case_id": "x", "amount": -5}).status_code == 422
    assert client.post("/api/decide", json={"case_id": "x", "amount": 5, "prior": 2}).status_code == 422
    r = decide(client, cid="bad", evidence=[{"source_id": "nope", "raw": 1, "observed_at": 1.0}])
    assert r.status_code == 200 and r.json()["ingest_problems"][0]["problem"] == "unknown_source"
    assert client.post("/api/verify/pkg_missing").status_code == 404


def test_outcome_attribution_and_integrity(client):
    decide(client, cid="fraudcase", prior=0.01)
    client.post("/api/outcomes", json={"case_id": "fraudcase", "label": 1, "ts": 2000.0})
    a = client.post("/api/attribute/pkg_fraudcase").json()
    assert a["status"] in ("identified", "unidentified", "no_failure")
    assert client.post("/api/outcomes", json={"case_id": "nosuch", "label": 1}).status_code == 422
    cp = client.post("/api/checkpoint").json()
    assert cp["seq"] >= 2
    integ = client.get("/api/integrity").json()
    assert integ["chain_ok"] and all(c["ok"] for c in integ["checkpoints"])


def test_ledger_sources_and_demo_load(client):
    assert client.get("/api/sources").json()["sources"]
    r = client.post("/api/demo/load", params={"scenario": "silent_wrong", "n": 400, "wait": True})
    assert r.status_code == 200
    assert client.get("/api/ledger").json()["counts"]["matured"] > 0
    assert client.get("/api/demo/timeline").json()["scenario"] == "silent_wrong"
    assert client.post("/api/demo/load", params={"scenario": "../etc", "n": 400}).status_code in (404, 422)
    assert client.post("/api/demo/load", params={"scenario": "silent_wrong", "n": 5}).status_code == 422
    assert client.get("/api/preview").status_code == 200
    assert client.get("/api/failures").status_code == 200
    assert client.get("/").status_code in (200, 404)


def test_demo_load_runs_in_background_and_reports_status(client):
    import time
    r = client.post("/api/demo/load", params={"scenario": "baseline_clean", "n": 150})
    assert r.status_code == 200 and r.json()["started"] is True
    again = client.post("/api/demo/load", params={"scenario": "baseline_clean", "n": 150})
    assert again.status_code in (200, 409)           # 409 while the first is still running
    for _ in range(120):
        st = client.get("/api/demo/status").json()
        if st["status"] != "running":
            break
        time.sleep(0.5)
    assert st["status"] == "done" and st["result"]["loaded"] == "baseline_clean"


def test_concurrent_api_posts_give_one_200_and_the_rest_409(client):
    from concurrent.futures import ThreadPoolExecutor
    body = {"case_id": "api-race", "amount": 300, "now": 1000.0,
            "evidence": [{"source_id": "consortium_alert", "raw": 0.9, "observed_at": 990.0}]}
    with ThreadPoolExecutor(8) as ex:
        codes = sorted(ex.map(lambda _: client.post("/api/decide", json=body).status_code, range(8)))
    assert codes == [200] + [409] * 7
    assert client.post("/api/decide", json=dict(body, case_id=" API-RACE ")).status_code == 409
    assert client.post("/api/decide", json=dict(body, case_id="a b")).status_code == 422


def test_write_endpoints_refuse_callers_without_the_admin_token(client):
    anon = TestClient(create_app())                       # no header
    body = {"case_id": "z1", "amount": 10, "evidence": []}
    for path, kw in (("/api/decide", {"json": body}), ("/api/outcomes", {"json": {"case_id": "z1", "label": 1,
                     "reviewer": "r"}}), ("/api/learn", {}), ("/api/rollback", {}), ("/api/checkpoint", {})):
        assert anon.post(path, **kw).status_code == 403, path
    wrong = TestClient(create_app(), headers={"X-Admin-Token": "nope"})
    assert wrong.post("/api/decide", json=body).status_code == 403
    assert anon.get("/api/health").status_code == 200 and anon.get("/api/sources").status_code == 200


def test_without_a_token_only_direct_loopback_is_allowed(client, monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN")
    body = {"case_id": "lb1", "amount": 10, "evidence": []}
    remote = TestClient(create_app())                                    # client host is "testclient"
    assert remote.post("/api/decide", json=body).status_code == 403
    local = TestClient(create_app(), client=("127.0.0.1", 5000))
    assert local.post("/api/decide", json=body).status_code == 200
    proxied = TestClient(create_app(), client=("127.0.0.1", 5000), headers={"X-Forwarded-For": "8.8.8.8"})
    assert proxied.post("/api/decide", json=dict(body, case_id="lb2")).status_code == 403


def test_client_clock_and_prior_are_ignored_unless_enabled(client, monkeypatch):
    monkeypatch.delenv("ALLOW_CLIENT_INPUTS")
    r = decide(client, cid="clk1", now=5.0, prior=0.9)
    pkg = r.json()["package"]
    assert pkg["decided_at"] > 1e9 and pkg["case"]["prior"] != 0.9


def test_demo_load_is_rate_limited(client):
    anon = TestClient(create_app())
    codes = [anon.post("/api/demo/load", params={"scenario": "baseline_clean", "n": 100}).status_code for _ in range(8)]
    assert 429 in codes
    assert anon.post("/api/demo/load", params={"scenario": "baseline_clean", "n": 100, "wait": True}).status_code in (403, 429)
