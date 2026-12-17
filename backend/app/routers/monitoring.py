from datetime import datetime, timedelta
from typing import Optional, Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Body
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Patient, VitalReading, Alert, RiskAssessment, SystemSetting, User
from ..deps import get_current_user, require_roles, visible_patients_query, assert_patient_access
from ..security import utcnow
from ..audit import log_action
from ..config import FRESHNESS_MINUTES
from ..ml.features import PARAMS, simulated_label
from ..ml.predict import analyze_patient
from ..services.early_warning import get_config, evaluate_reading, missing_observation_status
from ..realtime.ws_manager import manager
from ..devices.adapters import validate_observation
from ..devices.simulator import simulator
from .helpers import (sources_for_mode, latest_risk_map, latest_assessment_map, reading_dict, alert_dict,
                      risk_dict, LIVE_SOURCES, DEMO_SOURCES)

router = APIRouter(prefix="/api", tags=["monitoring"])


def _parse_dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "").replace("+00:00", ""))
    except Exception:
        return None


@router.get("/monitoring/overview")
def monitoring_overview(mode: str = Query("all"), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    is_live = mode == "live"
    sources = sources_for_mode(mode)
    cfg = get_config(db)
    pats = visible_patients_query(db, user).filter(Patient.is_active == True).order_by(Patient.id).all()  # noqa: E712

    latest_by_patient = {}
    sub = (db.query(VitalReading.patient_id, func.max(VitalReading.id).label("mid"))
           .filter(VitalReading.source.in_(sources)).group_by(VitalReading.patient_id).subquery())
    for r in db.query(VitalReading).join(sub, VitalReading.id == sub.c.mid).all():
        latest_by_patient[r.patient_id] = r
    as_of_row = db.query(func.max(VitalReading.recorded_at)).filter(VitalReading.source.in_(sources)).scalar()
    as_of = (as_of_row or utcnow()) if not is_live else utcnow()

    all_risk = latest_risk_map(db)
    def risk_for(pid):
        r = all_risk.get(pid)
        if r is None:
            return None
        if mode == "live" and r.data_source == "monitoring_record":
            return None
        if mode == "demo" and r.data_source != "monitoring_record":
            return None
        return r

    open_alerts = db.query(Alert).filter(Alert.status == "open").all()
    alert_map = {}
    for a in open_alerts:
        alert_map.setdefault(a.patient_id, []).append(a)

    rows, counts = [], {"with_open_alerts": 0, "missing_observations": 0, "abnormal_latest": 0, "stale_latest": 0, "assessed": 0}
    for p in pats:
        latest = latest_by_patient.get(p.id)
        r = risk_for(p.id)
        is_monitored = p.monitoring_status == "monitored"
        fresh_min = None
        if latest:
            fresh_min = round(max(0.0, (as_of - latest.recorded_at).total_seconds() / 60.0), 1)
        miss = missing_observation_status(p, latest.recorded_at if latest else None, as_of, cfg) if (is_monitored or latest) else None
        ev = None
        if latest:
            vals = {k: getattr(latest, k) for k in PARAMS}
            ev = evaluate_reading({**vals, "recorded_at": latest.recorded_at.isoformat() + "Z",
                                   "received_at": latest.received_at.isoformat() + "Z"},
                                  p.baseline_vitals or {}, cfg,
                                  freshness_minutes=fresh_min if not is_live else max(0.0, (utcnow() - latest.received_at).total_seconds() / 60.0))
        alerts = alert_map.get(p.id, [])
        if alerts:
            counts["with_open_alerts"] += 1
        if miss and miss.get("is_missing"):
            counts["missing_observations"] += 1
        if latest:
            counts["abnormal_latest"] += 1 if (latest.simulated_label or 0) >= 1 or (r and r.risk_level != "normal") else 0
            if fresh_min is not None and fresh_min > FRESHNESS_MINUTES:
                counts["stale_latest"] += 1
        if r:
            counts["assessed"] += 1
        rows.append({
            "patient_id": p.id, "code": p.code, "name": ("De-identified participant" if user.role == "researcher" else p.name),
            "age": p.age, "conditions": p.conditions or [], "monitoring_status": p.monitoring_status,
            "monitoring_frequency": p.monitoring_frequency, "readings_per_day": p.readings_per_day,
            "latest": reading_dict(latest) if latest else None,
            "freshness_minutes": fresh_min, "fresh": (fresh_min is not None and fresh_min <= FRESHNESS_MINUTES),
            "missing": miss, "early_warning": ev,
            "risk": {"risk_level": r.risk_level, "risk_score": r.risk_score, "trend_direction": r.trend_direction,
                     "is_anomaly": r.is_anomaly, "assessed_at": r.assessed_at.isoformat() + "Z", "data_source": r.data_source} if r else None,
            "open_alerts": len(alerts), "highest_open_alert": sorted([a.level for a in alerts])[-1] if alerts else None,
        })
    return {"mode": mode, "sources": list(sources), "as_of": as_of.isoformat() + "Z",
            "dataset_timestamp": as_of_row.isoformat() + "Z" if as_of_row else None,
            "patients": rows, "counts": {"total": len(rows), **counts},
            "simulator": {"status": simulator.status, "scenario": simulator.scenario, "tick": simulator.tick,
                          "last_tick_at": simulator.last_tick_at.isoformat() + "Z" if simulator.last_tick_at else None},
            "live_available": db.query(VitalReading).filter(VitalReading.source.in_(LIVE_SOURCES)).count() > 0,
            "notice": "CareProof AI - decision-support prototype. Not a substitute for clinical judgement."}


@router.get("/monitoring/quality")
def monitoring_quality(mode: str = Query("all"), days: int = Query(30, ge=1, le=90), user=Depends(get_current_user),
                       db: Session = Depends(get_db)):
    sources = sources_for_mode(mode)
    rows = db.query(VitalReading).filter(VitalReading.source.in_(sources)).order_by(VitalReading.recorded_at).all()
    total = len(rows)
    delayed = sum(1 for r in rows if r.received_at and (r.received_at - r.recorded_at).total_seconds() / 60 > 20)
    suspect = sum(1 for r in rows if r.quality_status != "valid")
    incomplete = sum(1 for r in rows if any(getattr(r, k) is None for k in ("hr", "spo2", "sbp", "dbp", "temp", "rr")))
    abnormal = sum(1 for r in rows if (r.simulated_label or 0) >= 1)
    by_source = dict(db.query(VitalReading.source, func.count(VitalReading.id)).filter(VitalReading.source.in_(sources))
                     .group_by(VitalReading.source).all())
    return {"mode": mode, "total_readings": total, "delayed": delayed, "suspect_quality": suspect,
            "incomplete": incomplete, "abnormal_flagged": abnormal, "by_source": by_source,
            "completeness_pct": round((total - incomplete) / total * 100, 1) if total else 0,
            "timeliness_pct": round((total - delayed) / total * 100, 1) if total else 0}


@router.get("/alerts")
def list_alerts(status: str = "", level: str = "", patient_id: Optional[int] = None, limit: int = 100,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Alert)
    if status:
        q = q.filter(Alert.status == status)
    if level:
        q = q.filter(Alert.level == level)
    if patient_id:
        q = q.filter(Alert.patient_id == patient_id)
    rows = q.order_by(Alert.created_at.desc()).limit(min(300, max(1, limit))).all()
    visible = {p.id for p in visible_patients_query(db, user).all()}
    rows = [a for a in rows if a.patient_id in visible]
    codes = {p.id: p.code for p in db.query(Patient.id, Patient.code).all()}
    return [{**alert_dict(a), "patient_code": codes.get(a.patient_id)} for a in rows]


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: int, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role not in ("admin", "doctor", "nurse"):
        raise HTTPException(status_code=403, detail="This role cannot acknowledge alerts")
    a = db.query(Alert).filter(Alert.id == alert_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found")
    p = db.query(Patient).filter(Patient.id == a.patient_id).first()
    assert_patient_access(db, user, p)
    if a.status == "resolved":
        raise HTTPException(status_code=400, detail="Alert is already resolved")
    a.status = "acknowledged"
    a.acknowledged_by = f"{user.name} ({user.role})"
    a.acknowledged_at = utcnow()
    log_action(db, user, "alert_acknowledged", "alert", a.id, a.title, request.client.host if request.client else None, commit=False)
    db.commit()
    manager.push_threadsafe({"type": "alert_update", "data": alert_dict(a)})
    return alert_dict(a)


@router.post("/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: int, request: Request, note: str = Body("", embed=True), user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    if user.role not in ("admin", "doctor", "nurse"):
        raise HTTPException(status_code=403, detail="This role cannot resolve alerts")
    a = db.query(Alert).filter(Alert.id == alert_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found")
    p = db.query(Patient).filter(Patient.id == a.patient_id).first()
    assert_patient_access(db, user, p)
    now = utcnow()
    if not a.acknowledged_at:
        a.acknowledged_by = f"{user.name} ({user.role})"
        a.acknowledged_at = now
    a.status = "resolved"
    a.resolved_by = f"{user.name} ({user.role})"
    a.resolved_at = now
    a.resolution_note = (note or "Resolved by clinician review.")[:1000]
    log_action(db, user, "alert_resolved", "alert", a.id, a.title, request.client.host if request.client else None, commit=False)
    db.commit()
    manager.push_threadsafe({"type": "alert_update", "data": alert_dict(a)})
    return alert_dict(a)


@router.post("/ingest/observations")
def ingest_observations(request: Request, payload: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    """External device/API ingestion (provider webhook). Requires X-Device-Key header."""
    key_row = db.query(SystemSetting).filter(SystemSetting.key == "device_ingest_key").first()
    expected_key = (key_row.value or {}).get("key") if key_row else None
    supplied = request.headers.get("X-Device-Key", "")
    if not expected_key or supplied != expected_key:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Device-Key")
    clean, errors = validate_observation(payload)
    if errors:
        raise HTTPException(status_code=422, detail=errors)
    pref = clean["patient_ref"]
    p = None
    if isinstance(pref, int) or (isinstance(pref, str) and pref.isdigit()):
        p = db.query(Patient).filter(Patient.id == int(pref)).first()
    if p is None:
        p = db.query(Patient).filter(Patient.code == str(pref)).first()
    if p is None:
        raise HTTPException(status_code=404, detail=f"Unknown patient reference: {pref}")
    now = utcnow()
    recorded_at = _parse_dt(clean.get("recorded_at")) or now
    if recorded_at > now + timedelta(minutes=5):
        raise HTTPException(status_code=422, detail="recorded_at cannot be in the future")
    vals = {k: clean["parameters"].get(k) for k in PARAMS}
    r = VitalReading(patient_id=p.id, recorded_at=recorded_at, received_at=now, **vals, source="device_api",
                     is_simulated=False, device_id=clean.get("device_id") or "EXTERNAL-GATEWAY",
                     quality_status="valid", quality_flags=[], scenario="device_api",
                     simulated_label=simulated_label(vals, p.baseline_vitals or {}))
    db.add(r); db.flush()
    cfg = get_config(db)
    fresh_min = max(0.0, (now - recorded_at).total_seconds() / 60.0)
    ev = evaluate_reading({**vals, "recorded_at": recorded_at.isoformat() + "Z", "received_at": now.isoformat() + "Z"},
                          p.baseline_vitals or {}, cfg, freshness_minutes=fresh_min)
    alert_out = None
    if ev["level"] in ("review_required", "urgent_escalation"):
        alert = Alert(patient_id=p.id, reading_id=r.id, level=ev["level"],
                      title=f"Device-ingested signal: {p.code} - {ev['level'].replace('_', ' ')}",
                      reason="; ".join(ev["reasons"][:5]),
                      data_used={"values": vals, "baseline": p.baseline_vitals, "recorded_at": recorded_at.isoformat() + "Z",
                                 "data_source": "device_api", "device_id": r.device_id,
                                 "disclaimer": "Operational decision-support signal. Not a diagnosis."},
                      source="rule_engine", created_at=now)
        db.add(alert); db.flush()
        alert_out = {"id": alert.id, "level": alert.level, "title": alert.title}
    db.commit()
    risk = analyze_patient(db, p, store=True, create_alert=True)
    log_action(db, None, "device_observation_ingested", "patient", p.id, f"reading={r.id} device={r.device_id}",
               request.client.host if request.client else None)
    manager.push_threadsafe({"type": "vital_update", "data": {
        "patient_id": p.id, "patient_code": p.code, "reading_id": r.id,
        "recorded_at": r.recorded_at.isoformat() + "Z", "received_at": r.received_at.isoformat() + "Z",
        "values": vals, "source": "device_api", "is_simulated": False, "alert": alert_out,
        "risk": {"risk_level": risk.get("risk_level"), "risk_score": risk.get("risk_score")} if isinstance(risk, dict) else None,
    }})
    return {"accepted": True, "reading_id": r.id, "patient_code": p.code, "early_warning": {"level": ev["level"], "reasons": ev["reasons"]},
            "alert": alert_out, "risk_level": risk.get("risk_level") if isinstance(risk, dict) else None}
