def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert "decision-support" in r.json()["notice"].lower()


def test_dashboard_dynamic_consistency(client, tokens):
    d = client.get("/api/dashboard/summary?days=30&mode=demo", headers=tokens["admin"]).json()
    k = d["kpis"]
    assert k["total_patients"] == 100 and k["total_caregivers"] == 20 and k["total_equipment"] == 50
    assert k["monitored_patients"] == sum(1 for p in client.get("/api/patients", headers=tokens["admin"]).json() if p["monitoring_status"] == "monitored")
    s = client.get("/api/careproof/summary", headers=tokens["admin"]).json()
    assert abs(k["avg_careproof_score"] - s["avg_score"]) <= 0.2
    assert len(d["vital_trends"]) > 0 and len(d["score_distribution"]) == 5
    assert sum(x["count"] for x in d["equipment_status"]) == 50
    live = client.get("/api/dashboard/summary?days=30&mode=live", headers=tokens["admin"]).json()
    assert live["mode"]["mode"] == "live"
    assert live["mode"]["sources"] == ["device_stream", "manual", "device_api"]


def test_patient_crud_and_validation(client, tokens):
    r = client.post("/api/patients", headers=tokens["admin"], json={
        "name": "[Synthetic] API Test Patient", "age": 67, "gender": "female",
        "conditions": ["Hypertension"], "care_plan": "Monitor q6h", "monitoring_frequency": "q6h",
        "baseline_vitals": {"hr": 80, "spo2": 96, "sbp": 130, "dbp": 80, "temp": 36.7, "rr": 16}})
    assert r.status_code == 201
    p = r.json(); pid = p["id"]
    assert p["code"].startswith("CP-P") and p["readings_per_day"] == 4
    r = client.patch(f"/api/patients/{pid}", headers=tokens["doctor"], json={"age": 68, "monitoring_status": "paused"})
    assert r.status_code == 200 and r.json()["age"] == 68
    r = client.delete(f"/api/patients/{pid}", headers=tokens["admin"])
    assert r.status_code == 200
    assert all(x["id"] != pid for x in client.get("/api/patients", headers=tokens["admin"]).json())
    bad = client.post("/api/patients", headers=tokens["admin"], json={"name": "X", "age": 500})
    assert bad.status_code == 422
    # nurses cannot create patients
    assert client.post("/api/patients", headers=tokens["nurse"], json={"name": "X", "age": 40}).status_code == 403


def test_manual_vital_sign_creates_early_warning_alert(client, tokens):
    body = {"patient_id": 3, "hr": 132, "spo2": 88, "sbp": 92, "dbp": 60, "temp": 38.4, "rr": 28}
    r = client.post("/api/patients/3/vitals", headers=tokens["nurse"], json=body)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["reading"]["source"] == "manual" and j["reading"]["is_simulated"] is False
    assert j["early_warning"]["level"] == "urgent_escalation"
    assert j["early_warning"]["emergency_instructions"], "urgent reading must carry emergency instructions"
    alerts = client.get("/api/patients/3/alerts", headers=tokens["nurse"]).json()
    assert any(a["level"] == "urgent_escalation" for a in alerts)
    # nurse cannot post for unassigned patient
    r = client.post("/api/patients/40/vitals", headers=tokens["nurse"], json={"patient_id": 40, "hr": 80})
    assert r.status_code == 403


def test_alert_workflow(client, tokens):
    alerts = client.get("/api/alerts?status=open&level=urgent_escalation&limit=10", headers=tokens["doctor"]).json()
    assert len(alerts) > 0
    aid = alerts[0]["id"]
    r = client.post(f"/api/alerts/{aid}/acknowledge", headers=tokens["doctor"])
    assert r.status_code == 200 and r.json()["status"] == "acknowledged" and r.json()["acknowledged_by"]
    r = client.post(f"/api/alerts/{aid}/resolve", headers=tokens["doctor"], json={"note": "Reviewed"})
    assert r.status_code == 200 and r.json()["status"] == "resolved" and r.json()["resolution_note"] == "Reviewed"
    assert client.post(f"/api/alerts/{aid}/acknowledge", headers=tokens["doctor"]).status_code == 400
    assert client.post(f"/api/alerts/{aid}/acknowledge", headers=tokens["researcher"]).status_code == 403


def test_external_device_ingestion_requires_key(client, tokens):
    bad = client.post("/api/ingest/observations", headers={"X-Device-Key": "nope"},
                      json={"patient_code": "CP-P004", "hr": 76})
    assert bad.status_code == 401
    good = client.post("/api/ingest/observations", headers={"X-Device-Key": "careproof-ingest-key-2026"},
                       json={"patient_code": "CP-P004", "hr": 76, "spo2": 97, "sbp": 122, "dbp": 78,
                             "temp": 36.8, "rr": 16, "device_id": "TEST-PULSE-OX-01"})
    assert good.status_code == 200, good.text
    assert good.json()["accepted"] is True and good.json()["patient_code"] == "CP-P004"
    v = client.get("/api/patients/4/vitals?days=90&mode=live", headers=tokens["doctor"]).json()
    assert any(x["source"] == "device_api" and x["device_id"] == "TEST-PULSE-OX-01" for x in v["readings"])
    missing = client.post("/api/ingest/observations", headers={"X-Device-Key": "careproof-ingest-key-2026"},
                          json={"patient_code": "UNKNOWN-CODE", "hr": 76})
    assert missing.status_code == 404


def test_equipment_lifecycle(client, tokens):
    r = client.post("/api/equipment", headers=tokens["admin"], json={
        "name": "Test Pulse Oximeter", "category": "pulse_oximeter", "manufacturer": "TestCo",
        "model": "T-1", "serial_number": "SN-TEST-1", "status": "calibration_expired",
        "calibration_due": "2025-01-01", "patient_id": 6})
    assert r.status_code == 201
    eid = r.json()["id"]
    assert r.json()["status"] == "calibration_expired"
    r = client.post(f"/api/equipment/{eid}/service", headers=tokens["doctor"],
                    json={"service_type": "calibration", "outcome": "passed", "notes": "Verified against reference"})
    assert r.status_code == 201
    assert r.json()["equipment"]["status"] == "operational"
    d = client.get(f"/api/equipment/{eid}", headers=tokens["admin"]).json()
    assert any(s["service_type"] == "calibration" and s["verified"] for s in d["services"])
    r = client.post(f"/api/equipment/{eid}/service", headers=tokens["doctor"],
                    json={"service_type": "fault_report", "outcome": "open", "notes": "cracked screen"})
    assert r.json()["equipment"]["status"] == "under_repair"
    assert client.delete(f"/api/equipment/{eid}", headers=tokens["doctor"]).status_code == 403
    assert client.delete(f"/api/equipment/{eid}", headers=tokens["admin"]).status_code == 200
    assert client.get(f"/api/equipment/{eid}", headers=tokens["admin"]).json()["status"] == "retired"


def test_caregiver_competency_and_assessment_rules(client, tokens):
    rows = client.get("/api/caregivers", headers=tokens["admin"]).json()
    assert len(rows) == 20
    first = client.get(f"/api/caregivers/{rows[0]['id']}", headers=tokens["admin"]).json()
    assert len(first["categories"]) == 9 and "method_note" in first
    # theory-only does not create validated practical competence
    r = client.post(f"/api/caregivers/{rows[0]['id']}/assessments", headers=tokens["doctor"],
                    json={"category": "vital_signs", "method": "theory_quiz", "score": 95})
    assert r.status_code == 201 and r.json()["is_validated"] is False
    # a practical assessment cannot be marked validated without the assessor qualification
    r = client.post(f"/api/caregivers/{rows[0]['id']}/assessments", headers=tokens["doctor"],
                    json={"category": "vital_signs", "method": "practical_assessment", "score": 90, "is_validated": True})
    assert r.status_code == 400
    r = client.post(f"/api/caregivers/{rows[0]['id']}/assessments", headers=tokens["doctor"],
                    json={"category": "vital_signs", "method": "practical_assessment", "score": 90,
                          "is_validated": True, "assessor_qualification": "Senior Clinical Nurse Educator",
                          "assessor_name": "Dr. A. Bhatt"})
    assert r.status_code == 201 and r.json()["is_validated"] is True
    # nurses cannot add assessments
    r = client.post(f"/api/caregivers/{rows[0]['id']}/assessments", headers=tokens["nurse"],
                    json={"category": "vital_signs", "method": "theory_quiz", "score": 80})
    assert r.status_code == 403


def test_incident_workflow_guards(client, tokens):
    r = client.post("/api/incidents", headers=tokens["nurse"], json={
        "patient_id": 3, "category": "delayed_escalation", "severity": "high",
        "description": "Escalation delayed in test scenario", "action_taken": "Supervisor informed"})
    assert r.status_code == 201
    iid = r.json()["id"]
    # nurse can acknowledge but not resolve/close
    assert client.patch(f"/api/incidents/{iid}", headers=tokens["nurse"], json={"escalation_status": "acknowledged"}).status_code == 200
    assert client.patch(f"/api/incidents/{iid}", headers=tokens["nurse"], json={"escalation_status": "closed"}).status_code == 403
    # closing requires resolution + root cause + preventive action
    r = client.patch(f"/api/incidents/{iid}", headers=tokens["doctor"], json={"escalation_status": "closed"})
    assert r.status_code == 400
    r = client.patch(f"/api/incidents/{iid}", headers=tokens["doctor"], json={
        "resolution": "Reviewed", "root_cause": "Response window not followed", "preventive_action": "Retraining",
        "escalation_status": "closed"})
    assert r.status_code == 200 and r.json()["escalation_status"] == "closed" and r.json()["closed_by"]
    a = client.get("/api/incidents/analytics", headers=tokens["doctor"]).json()
    assert a["total"] >= 1 and "by_category" in a and "repeated" in a


def test_reports_pdf_and_csv(client, tokens):
    r = client.post("/api/reports/generate", headers=tokens["doctor"],
                    json={"report_type": "patient_monitoring", "format": "pdf", "patient_id": 1, "params": {"days": 7}})
    assert r.status_code == 200
    d = client.get(r.json()["download_url"], headers=tokens["doctor"])
    assert d.status_code == 200 and d.content[:4] == b"%PDF"
    r = client.post("/api/reports/generate", headers=tokens["researcher"],
                    json={"report_type": "careproof_assessment", "format": "csv", "patient_id": 1})
    assert r.status_code == 200
    d = client.get(r.json()["download_url"], headers=tokens["researcher"])
    text = d.content.decode()
    assert "report_id" in text and "RPT-" in text and "limitations" in text and "SYNTHETIC" not in text
    r = client.post("/api/reports/generate", headers=tokens["admin"],
                    json={"report_type": "research_pilot_analysis", "format": "pdf"})
    assert r.status_code == 200 and client.get(r.json()["download_url"], headers=tokens["admin"]).content[:4] == b"%PDF"
    r = client.post("/api/reports/generate", headers=tokens["admin"], json={"report_type": "unknown_type", "format": "pdf"})
    assert r.status_code == 400
    # nurse can only generate reports for assigned patients
    r = client.post("/api/reports/generate", headers=tokens["nurse"],
                    json={"report_type": "patient_monitoring", "format": "pdf", "patient_id": 50})
    assert r.status_code == 403


def test_research_workspace(client, tokens):
    p = client.get("/api/research/protocol", headers=tokens["researcher"]).json()
    assert "objective" in p["sections"] and "PROPOSED" in p["note"].upper()
    r = client.put("/api/research/protocol", headers=tokens["researcher"],
                   json={"sections": p["sections"], "status": "proposed"})
    assert r.status_code == 200
    assert client.put("/api/research/protocol", headers=tokens["doctor"], json={"sections": {}}).status_code == 403
    pilot = client.get("/api/research/pilot-analysis", headers=tokens["researcher"]).json()
    assert "not clinical research findings" in pilot["data_type"].lower()
    assert pilot["careproof"]["assessed_patients"] == 100
    assert pilot["ml"]["random_forest"]["macro_f1"] is not None
    assert "NOT evidence of causation" in pilot["associations"]["note"]


def test_settings_and_user_management(client, tokens):
    assert client.put("/api/settings", headers=tokens["doctor"], json={"early_warning": {"thresholds": {}}}).status_code == 403
    s = client.get("/api/settings", headers=tokens["admin"]).json()
    cfg = s["early_warning"]
    r = client.put("/api/settings", headers=tokens["admin"], json={"early_warning": cfg})
    assert r.status_code == 200
    # admin creates a new researcher user who can log in
    import uuid
    email = f"newuser{uuid.uuid4().hex[:6]}@careproof.local"
    r = client.post("/api/users", headers=tokens["admin"], json={"email": email, "name": "New Researcher", "role": "researcher", "password": "Passw0rd!"})
    assert r.status_code == 201
    r = client.post("/api/auth/login", json={"email": email, "password": "Passw0rd!"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "researcher"
    logs = client.get("/api/audit-logs?limit=20", headers=tokens["admin"]).json()
    assert any(l["action"] == "login" for l in logs)
