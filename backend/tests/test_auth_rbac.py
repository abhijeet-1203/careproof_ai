def test_login_success_and_failure(client, tokens):
    r = client.post("/api/auth/login", json={"email": "admin@careproof.local", "password": "wrong"})
    assert r.status_code == 401
    r = client.get("/api/auth/me", headers=tokens["admin"])
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin"
    # cookie session is set by login; clear it to test unauthenticated access
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/patients").status_code == 401


def test_admin_only_routes(client, tokens):
    assert client.get("/api/users", headers=tokens["admin"]).status_code == 200
    for role in ("doctor", "nurse", "caregiver", "researcher"):
        assert client.get("/api/users", headers=tokens[role]).status_code == 403
        assert client.get("/api/audit-logs", headers=tokens[role]).status_code == 403
    r = client.post("/api/patients", headers=tokens["nurse"], json={"name": "Blocked", "age": 50})
    assert r.status_code == 403
    r = client.post("/api/patients", headers=tokens["researcher"], json={"name": "Blocked", "age": 50})
    assert r.status_code == 403


def test_nurse_scoped_to_assigned_patients(client, tokens):
    r = client.get("/api/patients", headers=tokens["nurse"])
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) > 0
    nurse_me = client.get("/api/auth/me", headers=tokens["nurse"]).json()["user"]
    assert all(p["assigned_nurse_id"] == nurse_me["id"] for p in rows)
    unassigned_id = 99
    assert client.get(f"/api/patients/{unassigned_id}", headers=tokens["nurse"]).status_code == 403


def test_caregiver_scoped_to_assigned_patients(client, tokens):
    rows = client.get("/api/patients", headers=tokens["caregiver"]).json()
    assert len(rows) > 0
    r = client.get("/api/patients/99", headers=tokens["caregiver"])
    assert r.status_code == 403


def test_researcher_sees_deidentified_patients(client, tokens):
    rows = client.get("/api/patients", headers=tokens["researcher"]).json()
    assert len(rows) == 100
    assert all(p["deidentified"] and "De-identified" in p["name"] for p in rows)
    assert all("Synthetic" not in p["name"] for p in rows)
    # read-only
    r = client.post("/api/incidents", headers=tokens["researcher"], json={"category": "patient_fall", "description": "test incident"})
    assert r.status_code == 403
    r = client.post("/api/equipment", headers=tokens["researcher"], json={"name": "X", "category": "thermometer"})
    assert r.status_code == 403
