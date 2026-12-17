"""Inference: risk classification, anomaly detection, trend, missingness and explanations."""
import json
from datetime import timedelta
from typing import List, Dict, Optional
import numpy as np
import joblib
from sqlalchemy.orm import Session
from sqlalchemy import desc

from ..config import MODELS_DIR, MODEL_VERSION
from ..models import Patient, VitalReading, RiskAssessment, Alert
from ..security import utcnow
from .features import (FEATURE_NAMES, PARAMS, build_window_features, reading_to_dict,
                       trend_analysis, missingness_analysis)

_ART = None
_EXPLAINER = None

LABEL_TO_LEVEL = {0: "normal", 1: "review", 2: "urgent"}
LEVEL_TO_ALERT = {"review": "review_required", "urgent": "urgent_escalation"}

_PRETTY = {
    "hr": "Heart rate", "spo2": "SpO2", "sbp": "Systolic BP", "dbp": "Diastolic BP",
    "temp": "Temperature", "rr": "Respiratory rate", "glucose": "Blood glucose",
}
_SUFFIX = {
    "latest": "latest value", "delta": "change from baseline", "min": "window minimum",
    "max": "window maximum", "mean": "window mean", "slope": "trend per hour",
}


def pretty_feature(name: str) -> str:
    if name in ("missing_pct", "max_gap_hours", "delayed_ratio", "suspect_ratio", "observed_count", "glucose_measured"):
        return {"missing_pct": "Missing readings share", "max_gap_hours": "Longest gap (hours)",
                "delayed_ratio": "Delayed readings share", "suspect_ratio": "Suspect-quality readings share",
                "observed_count": "Observed readings in window", "glucose_measured": "Glucose measured"}[name]
    for p, label in _PRETTY.items():
        if name.startswith(p + "_"):
            return f"{label} – {_SUFFIX.get(name[len(p) + 1:], name)}"
    return name


def load_artifacts():
    global _ART
    if _ART is None:
        meta_path = MODELS_DIR / "metadata.json"
        if not meta_path.exists():
            raise FileNotFoundError("Trained models not found. Run `python -m app.ml.train` (or bootstrap).")
        _ART = {
            "rf": joblib.load(MODELS_DIR / "risk_rf.joblib"),
            "logreg": joblib.load(MODELS_DIR / "risk_logreg.joblib"),
            "iso": joblib.load(MODELS_DIR / "anomaly_if.joblib"),
            "metadata": json.loads(meta_path.read_text()),
        }
    return _ART


def get_metadata() -> dict:
    art = load_artifacts()
    return art["metadata"]


def _probs(model, x: np.ndarray) -> Dict[int, float]:
    p = model.predict_proba(x.reshape(1, -1))[0]
    out = {0: 0.0, 1: 0.0, 2: 0.0}
    for c, v in zip(model.classes_, p):
        out[int(c)] = float(v)
    return out


def _shap_factors(x: np.ndarray, class_idx: int, top_k: int = 6) -> List[dict]:
    global _EXPLAINER
    art = load_artifacts()
    rf = art["rf"]
    vals = None
    try:
        if _EXPLAINER is None:
            import shap
            _EXPLAINER = shap.TreeExplainer(rf)
        sv = _EXPLAINER.shap_values(x.reshape(1, -1))
        if isinstance(sv, list):
            vals = np.asarray(sv[class_idx])[0]
        else:
            arr = np.asarray(sv)
            if arr.ndim == 3:
                vals = arr[0, :, class_idx] if arr.shape[2] > class_idx else arr[class_idx, 0, :]
            elif arr.ndim == 2:
                vals = arr[0]
            else:
                vals = arr
        vals = np.asarray(vals, dtype=float).flatten()
        if vals.shape[0] != len(FEATURE_NAMES):
            vals = None
    except Exception:
        vals = None
    if vals is None:
        imp = np.asarray(rf.feature_importances_, dtype=float)
        scale = np.maximum(np.abs(x), 1e-6)
        vals = imp * np.sign(x) * (1.0 + np.log1p(np.abs(x)))  # transparent fallback, not SHAP
        method = "feature_importance_fallback"
    else:
        method = "shap_tree"
    order = np.argsort(-np.abs(vals))[:top_k]
    return [{
        "feature": FEATURE_NAMES[i], "label": pretty_feature(FEATURE_NAMES[i]),
        "value": round(float(x[i]), 2), "contribution": round(float(vals[i]), 4),
        "direction": "increases risk" if vals[i] > 0 else "decreases risk",
    } for i in order] + [{"_method": method}]


def describe_findings(vals: dict, baseline: dict) -> List[str]:
    """Human-readable reasons for why a reading matches a simulated operational rule."""
    baseline = baseline or {}
    out = []

    def d(k):
        a, b = vals.get(k), baseline.get(k)
        return (a - b) if (a is not None and b is not None) else None
    checks = [
        ("spo2", "<", 90, "urgent"), ("hr", "<", 45, "urgent"), ("hr", ">", 130, "urgent"),
        ("sbp", "<", 85, "urgent"), ("sbp", ">", 180, "urgent"), ("dbp", ">", 120, "urgent"),
        ("temp", ">=", 39.5, "urgent"), ("temp", "<", 35.0, "urgent"), ("rr", "<", 8, "urgent"),
        ("rr", ">", 30, "urgent"), ("glucose", "<", 54, "urgent"), ("glucose", ">", 400, "urgent"),
        ("spo2", "delta<=", -6, "urgent"), ("sbp", "delta<=", -30, "urgent"),
        ("spo2", "<", 94, "review"), ("hr", "<", 55, "review"), ("hr", ">", 110, "review"),
        ("sbp", "<", 100, "review"), ("sbp", ">", 150, "review"), ("dbp", ">", 95, "review"),
        ("temp", ">=", 38.0, "review"), ("rr", "<", 10, "review"), ("rr", ">", 22, "review"),
        ("spo2", "delta<=", -3, "review"), ("hr", "delta>=", 20, "review"), ("sbp", "delta>=", 25, "review"),
        ("temp", "delta>=", 1.2, "review"), ("rr", "delta>=", 5, "review"),
    ]
    for param, op, limit, level in checks:
        if op.startswith("delta"):
            v = d(param)
            cmp = v is not None and (v <= limit if op.startswith("delta<=") else v >= limit)
            if cmp:
                out.append(f"{_PRETTY[param]} change from baseline {v:+.1f} (rule {op.replace('delta', '')} {limit}) [{level}]")
            continue
        v = vals.get(param)
        if v is None:
            continue
        hit = (v < limit and op == "<") or (v > limit and op == ">") or (v >= limit and op == ">=")
        if hit:
            unit = {"spo2": "%", "hr": " bpm", "sbp": " mmHg", "dbp": " mmHg", "temp": " C", "rr": "/min", "glucose": " mg/dL"}[param]
            out.append(f"{_PRETTY[param]} {v:g}{unit} (rule {op} {limit}) [{level}]")
    return out


def classify_from_features(x: np.ndarray):
    """Fast path used by the live simulator: no SHAP, no DB."""
    art = load_artifacts()
    rf, iso = art["rf"], art["iso"]
    probs = _probs(rf, x)
    p0, p1, p2 = probs[0], probs[1], probs[2]
    if p2 >= 0.5:
        level = "urgent"
    elif (p1 + p2) >= 0.5:
        level = "review"
    else:
        level = "normal"
    decision = float(iso.decision_function(x.reshape(1, -1))[0])
    return {"risk_level": level, "probabilities": {"normal": round(p0, 4), "review": round(p1, 4), "urgent": round(p2, 4)},
            "risk_score": round(p2 + 0.5 * p1, 4), "anomaly_score": round(decision, 4), "is_anomaly": decision < 0}


def analyze_patient(db: Session, patient: Patient, store: bool = True, create_alert: bool = True,
                    source_expect: Optional[str] = None, now=None) -> Optional[dict]:
    q = db.query(VitalReading).filter(VitalReading.patient_id == patient.id)
    if source_expect:
        q = q.filter(VitalReading.source == source_expect)
    rows = q.order_by(desc(VitalReading.recorded_at)).limit(80).all()
    rows = list(reversed(rows))
    if len(rows) < 3:
        return None
    dicts = [reading_to_dict(r) for r in rows]
    anchor = dicts[-1]["recorded_at"]
    baseline = patient.baseline_vitals or {}
    x, meta = build_window_features(dicts, baseline, patient.readings_per_day or 4, anchor=anchor)
    fast = classify_from_features(x)
    trend = trend_analysis(dicts, anchor=anchor)
    miss = missingness_analysis(meta)
    class_idx = {"normal": 0, "review": 1, "urgent": 2}[fast["risk_level"]]
    factors = _shap_factors(x, class_idx)
    shap_method = "shap_tree"
    for f in factors:
        if "_method" in f:
            shap_method = f.pop("_method")
    factors = [f for f in factors if "feature" in f]
    latest = dicts[-1]
    findings = describe_findings({p: latest.get(p) for p in PARAMS}, baseline)
    latest_row = rows[-1]
    freshness = max(0.0, (utcnow() - latest_row.received_at).total_seconds() / 60.0)

    result = {
        "patient_id": patient.id, "assessed_at": utcnow(),
        "risk_level": fast["risk_level"], "risk_score": fast["risk_score"],
        "class_probabilities": fast["probabilities"],
        "anomaly_score": fast["anomaly_score"], "is_anomaly": fast["is_anomaly"], "anomaly_count": 1 if fast["is_anomaly"] else 0,
        "trend_direction": trend["direction"], "trend_details": {"flags": trend["flags"], "slopes": trend["slopes"]},
        "missingness": miss, "top_factors": factors, "shap_method": shap_method,
        "findings": findings,
        "window_start": meta["window_start"], "window_end": anchor,
        "latest_reading_id": latest_row.id, "latest_recorded_at": anchor.isoformat(),
        "latest_received_at": latest_row.received_at.isoformat(),
        "freshness_minutes": round(freshness, 1),
        "data_source": latest_row.source, "model_version": MODEL_VERSION,
        "is_simulated": bool(latest_row.is_simulated),
    }

    assessment = None
    if store:
        assessment = RiskAssessment(
            patient_id=patient.id, assessed_at=result["assessed_at"], risk_level=result["risk_level"],
            risk_score=result["risk_score"], class_probabilities=result["class_probabilities"],
            anomaly_score=result["anomaly_score"], is_anomaly=result["is_anomaly"],
            anomaly_count=result["anomaly_count"], trend_direction=result["trend_direction"],
            trend_details=result["trend_details"], missingness=result["missingness"], top_factors=factors,
            window_start=result["window_start"], window_end=result["window_end"],
            data_source=result["data_source"], model_version=MODEL_VERSION,
            is_simulated=result["is_simulated"])
        db.add(assessment)
        db.flush()
        result["id"] = assessment.id

    if create_alert and fast["risk_level"] in LEVEL_TO_ALERT:
        level = LEVEL_TO_ALERT[fast["risk_level"]]
        cutoff = utcnow() - timedelta(minutes=60)
        dup = (db.query(Alert).filter(Alert.patient_id == patient.id, Alert.level == level,
                                      Alert.status.in_(["open", "acknowledged"]),
                                      Alert.created_at >= cutoff).first())
        if dup is None:
            reason_bits = findings[:4] or [f"Model probability: urgent {fast['probabilities']['urgent']:.0%}, review {fast['probabilities']['review']:.0%}, normal {fast['probabilities']['normal']:.0%}"]
            if trend["flags"]:
                reason_bits.append("Trend: " + "; ".join(f"{f['parameter']} {f['direction']} {f['slope_per_hour']}/h" for f in trend["flags"][:3]))
            if miss["flags"]:
                reason_bits.append("Monitoring quality: " + ", ".join(miss["flags"]))
            alert = Alert(
                patient_id=patient.id, reading_id=latest_row.id, level=level,
                title=(f"AI risk signal: {patient.code} - {fast['risk_level'].upper()} review"
                       + (" (urgent clinical escalation)" if fast["risk_level"] == "urgent" else "")),
                reason=" | ".join(reason_bits),
                data_used={
                    "risk_score": fast["risk_score"], "probabilities": fast["probabilities"],
                    "latest_values": {p: latest.get(p) for p in PARAMS},
                    "baseline": baseline, "recorded_at": anchor.isoformat(),
                    "trend": trend, "missingness": miss,
                    "data_source": latest_row.source, "is_simulated": bool(latest_row.is_simulated),
                    "disclaimer": "Decision-support signal from the risk model. Not a diagnosis.",
                },
                source="ml_risk_model")
            db.add(alert)
            db.flush()
            result["alert_id"] = alert.id
    if store:
        db.commit()
    return result


def latest_assessments(db: Session, patient_ids: Optional[List[int]] = None) -> Dict[int, RiskAssessment]:
    from sqlalchemy import func
    sub = db.query(RiskAssessment.patient_id, func.max(RiskAssessment.id).label("mid"))
    if patient_ids:
        sub = sub.filter(RiskAssessment.patient_id.in_(patient_ids))
    sub = sub.group_by(RiskAssessment.patient_id).subquery()
    rows = db.query(RiskAssessment).join(sub, RiskAssessment.id == sub.c.mid).all()
    return {r.patient_id: r for r in rows}
