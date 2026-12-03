import time

import pytest
from fastapi.testclient import TestClient

import trustchain.api.routes as routes
from trustchain.api.app import create_app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "tok")           # the live routes must work WITHOUT it
    monkeypatch.delenv("LIVE_REQUIRES_ADMIN", raising=False)
    routes._live = None
    c = TestClient(create_app())
    yield c
    if routes._live is not None:
        routes._live.shutdown()
        routes._live = None


def test_live_flow_without_admin_token(client):
    assert client.get("/api/live/state").json() == {"started": False}
    assert client.post("/api/live/start?cps=25").status_code == 200
    time.sleep(2.0)
    s = client.get("/api/live/state").json()
    assert s["counts"]["cases"] > 10 and len(s["sources"]) == 6
    assert client.post("/api/live/fault", json={"kind": "silent_wrong", "source_id": "device_risk", "severity": 0.1}).status_code == 200
    assert client.post("/api/live/fault", json={"kind": "bogus", "source_id": "device_risk"}).status_code == 422
    assert client.post("/api/live/pause").status_code == 200
    time.sleep(0.6)
    t = client.post("/api/live/tamper").json()
    assert t["ok"]
    assert client.get("/api/integrity").json()["chain_ok"] is False
    v = client.post(f"/api/verify/{t['package_id']}").json()
    assert v["anchors"]["ok"] is False                   # consistent in itself, but no longer what the chain recorded
    assert client.post("/api/live/restore").json()["ok"]
    assert client.get("/api/integrity").json()["chain_ok"] is True


def test_live_can_be_locked_behind_admin_token(client, monkeypatch):
    monkeypatch.setenv("LIVE_REQUIRES_ADMIN", "1")
    assert client.post("/api/live/start").status_code == 403
    assert client.post("/api/live/start", headers={"x-admin-token": "tok"}).status_code == 200


def test_engine_bug_is_held_and_visible_in_the_api(client):
    import trustchain.engine.decide as dec
    client.post("/api/live/start?cps=25")
    time.sleep(1.0)
    assert client.post("/api/live/bug").json()["ok"]
    time.sleep(2.0)
    s = client.get("/api/live/state").json()
    assert s["engine_bug"] and s["gate"]["held"] > 5
    d = s["decisions"][0]
    assert d["gated"] and d["action"] == "HOLD"
    rel = client.get(f"/api/release/{d['package_id']}").json()
    assert rel["gated"] and rel["engine_action"] in ("ALLOW", "STEP_UP", "HOLD", "ESCALATE")
    assert client.post("/api/live/fixbug").json()["ok"]
    assert dec.posterior.__name__ == "posterior"
