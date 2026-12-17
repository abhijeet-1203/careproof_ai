def test_standard_config_has_five_pillars_twenty_indicators(client, tokens):
    cfg = client.get("/api/careproof/config", headers=tokens["admin"]).json()
    assert len(cfg["pillars"]) == 5
    assert len(cfg["indicators"]) == 20
    assert abs(sum(p["weight"] for p in cfg["pillars"]) - 100.0) < 1e-6
    assert sum(1 for i in cfg["indicators"] if i["critical"]) >= 5
    assert any(i["orientation"] == "negative" for i in cfg["indicators"])


def test_assessment_formula_gate_and_missing_evidence(client, tokens):
    r = client.post("/api/careproof/assess/5", headers=tokens["admin"])
    assert r.status_code == 200
    a = r.json()
    # indicator-level formula recomputed from observed/required for every applicable, evidenced indicator
    for ind in a["indicator_scores"]:
        assert ind["max_weight"] == ind["weight"]
        if not ind["applicable"]:
            assert ind["score"] == 0 and ind["ratio"] is None
            continue
        if ind["evidence_status"] == "missing":
            assert ind["score"] == 0, "missing evidence must score 0"
            continue
        req = max(1e-9, ind["required"])
        if ind["orientation"] == "negative":
            ratio = max(0.0, min(1.0, 1 - ind["observed"] / req))
        else:
            ratio = max(0.0, min(1.0, ind["observed"] / req))
        assert abs(ind["score"] - ratio * ind["weight"]) < 0.01, ind["code"]
    # pillar scores: (sum indicator score / sum applicable weights) * pillar weight
    for p in a["pillar_scores"]:
        rows = [i for i in a["indicator_scores"] if i["pillar"] == p["code"] and i["applicable"]]
        if rows:
            exp = sum(i["score"] for i in rows) / sum(i["weight"] for i in rows) * p["weight"]
            assert abs(p["score"] - exp) < 0.05, p["code"]
    # gate rule
    below = [i for i in a["indicator_scores"] if i["applicable"] and i["critical"] and i["score"] < 0.5 * i["max_weight"]]
    assert a["gate_status"] == ("blocked" if below else "pass")
    assert len(a["critical_failures"]) == len(below)
    if below:
        assert "BLOCKED" in a["score_band"] and "NOT a certification" in a["score_band"]
    else:
        assert "NOT a certification" in a["score_band"]
    # evidence completeness is a share in [0,1]
    assert 0.0 <= a["evidence_completeness"] <= 1.0


def test_assess_all_and_summary(client, tokens):
    r = client.post("/api/careproof/assess-all", headers=tokens["doctor"])
    assert r.status_code == 200 and r.json()["assessed"] == 100
    s = client.get("/api/careproof/summary", headers=tokens["doctor"]).json()
    assert s["assessed_patients"] == 100 and 0 < s["avg_score"] < 100
    assert len(s["pillar_averages"]) == 5


def test_careproof_config_is_admin_only_and_configurable(client, tokens):
    cfg = client.get("/api/careproof/config", headers=tokens["admin"]).json()
    for role in ("doctor", "nurse", "researcher"):
        r = client.put("/api/careproof/config", headers=tokens[role], json={"pillars": [{"code": "SAF", "weight": 25}]})
        assert r.status_code == 403
    ind = next(i for i in cfg["indicators"] if i["code"] == "SAF-01")
    old = ind["required_performance"]
    r = client.put("/api/careproof/config", headers=tokens["admin"],
                   json={"indicators": [{"code": "SAF-01", "required_performance": 0.5}]})
    assert r.status_code == 200
    new = next(i for i in r.json()["indicators"] if i["code"] == "SAF-01")
    assert new["required_performance"] == 0.5
    client.put("/api/careproof/config", headers=tokens["admin"], json={"indicators": [{"code": "SAF-01", "required_performance": old}]})
