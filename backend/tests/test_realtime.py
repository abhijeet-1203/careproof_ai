import time


def _ws_token(client):
    r = client.post("/api/auth/login", json={"email": "doctor@careproof.local", "password": "Doctor@123"})
    return r.json()["token"]


def test_websocket_requires_valid_token(client):
    import pytest
    with pytest.raises(Exception):
        with client.websocket_connect("/ws?token=invalid") as ws:
            ws.receive_json()


def test_websocket_hellos_and_simulator_updates(client, tokens):
    tok = _ws_token(client)
    with client.websocket_connect(f"/ws?token={tok}") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "hello" and "simulator" in hello["data"]
        r = client.post("/api/devices/simulator/start", headers=tokens["doctor"],
                        json={"scenario": "mixed", "interval_s": 0.5, "patient_ids": [1, 2]})
        assert r.status_code == 200 and r.json()["status"] == "running"
        seen_types = set()
        deadline = time.time() + 8
        while time.time() < deadline and "vital_update" not in seen_types:
            msg = ws.receive_json()
            seen_types.add(msg["type"])
            if msg["type"] == "vital_update":
                d = msg["data"]
                assert d["source"] == "device_stream" and d["is_simulated"] is True
                assert "risk" in d and "values" in d
        assert "vital_update" in seen_types
    st = client.get("/api/devices/simulator", headers=tokens["doctor"]).json()
    assert st["status"] == "running" and st["stats"]["readings"] > 0
    r = client.post("/api/devices/simulator/pause", headers=tokens["doctor"])
    assert r.json()["status"] == "paused"
    r = client.post("/api/devices/simulator/inject", headers=tokens["doctor"], json={"patient_id": 1, "event": "abnormal"})
    assert r.status_code == 200
    r = client.post("/api/devices/simulator/resume", headers=tokens["doctor"])
    assert r.json()["status"] == "running"
    time.sleep(1.5)
    r = client.post("/api/devices/simulator/stop", headers=tokens["doctor"])
    assert r.json()["status"] == "stopped"
    reads = client.get("/api/patients/1/vitals?days=90&mode=live", headers=tokens["doctor"]).json()
    dev = [x for x in reads["readings"] if x["source"] == "device_stream"]
    assert len(dev) > 0 and all(x["is_simulated"] for x in dev)


def test_simulator_permissions_and_inject_validation(client, tokens):
    assert client.post("/api/devices/simulator/start", headers=tokens["nurse"], json={}).status_code == 403
    r = client.post("/api/devices/simulator/inject", headers=tokens["doctor"], json={"patient_id": 9999, "event": "abnormal"})
    assert r.status_code == 400
