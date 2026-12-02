"""HTTP round trip: decide -> verify -> outcome -> attribute -> integrity."""
import pytest
from fastapi.testclient import TestClient

from trustchain.api.app import create_app
from trustchain.api.deps import state
from trustchain.runtime import System


@pytest.fixture
def client(tmp_path):
    state.replace(System(key_path=str(tmp_path / "k"), checkpoint_dir=str(tmp_path / "cp"), samples=100))
    yield TestClient(create_app())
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
