from datetime import timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import (Patient, Caregiver, Equipment, Alert, Incident, VitalReading, RiskAssessment,
                      CareProofAssessment, OutcomeRecord)
from ..deps import get_current_user
from ..security import utcnow
from ..config import DATASET_NOTICE
from ..services.competency import caregiver_competency
from .helpers import (sources_for_mode, latest_risk_map, latest_assessment_map, alert_dict, LIVE_SOURCES)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(days: int = Query(30, ge=1, le=90), mode: str = Query("all"), user=Depends(get_current_user),
            db: Session = Depends(get_db)):
    now = utcnow()
    since = now - timedelta(days=days)
    sources = sources_for_mode(mode)
    is_live = mode == "live"

    q_read = db.query(VitalReading).filter(VitalReading.source.in_(sources))
    latest_read = q_read.order_by(VitalReading.recorded_at.desc()).first()
    as_of = latest_read.recorded_at if latest_read else now
    readings_in_range = q_read.filter(VitalReading.recorded_at >= since).count()

    total_patients = db.query(Patient).filter(Patient.is_active == True).count()  # noqa: E712
    monitored = db.query(Patient).filter(Patient.monitoring_status == "monitored", Patient.is_active == True).count()  # noqa: E712
    total_caregivers = db.query(Caregiver).count()
    active_caregivers = db.query(Caregiver).filter(Caregiver.status == "active").count()
    total_equipment = db.query(Equipment).count()
    eq_attention = db.query(Equipment).filter(Equipment.status.in_(["maintenance_due", "calibration_expired", "under_repair"])).count()
    eq_status = dict(db.query(Equipment.status, func.count(Equipment.id)).group_by(Equipment.status).all())

    if mode == "live":
        alert_mode_filter = (Alert.source == "ml_risk_model_live")
    elif mode == "demo":
        alert_mode_filter = (Alert.source != "ml_risk_model_live")
    else:
        alert_mode_filter = ~Alert.id.is_(None)  # every alert
    open_alerts = db.query(Alert).filter(Alert.status == "open", alert_mode_filter)
    patients_with_alerts = db.query(func.count(func.distinct(Alert.patient_id))).filter(
        Alert.status == "open", alert_mode_filter).scalar() or 0
    urgent_open = open_alerts.filter(Alert.level == "urgent_escalation").count()

    lmap = latest_assessment_map(db)
    assessments = list(lmap.values())
    avg_score = round(sum(a.total_score for a in assessments) / len(assessments), 1) if assessments else 0
    compliance = round(sum(1 for a in assessments if a.gate_status == "pass") / len(assessments) * 100, 1) if assessments else 0
    bands = []
    for label, lo, hi in [("90-100", 90, 100.01), ("80-89", 80, 90), ("65-79", 65, 80), ("50-64", 50, 65), ("<50", 0, 50)]:
        n = sum(1 for a in assessments if lo <= a.total_score < hi and a.gate_status == "pass")
        bands.append({"band": label, "count": n})
    blocked = sum(1 for a in assessments if a.gate_status == "blocked")

    # outcomes (latest per patient)
    sub = db.query(OutcomeRecord.patient_id, func.max(OutcomeRecord.id).label("mid")).group_by(OutcomeRecord.patient_id).subquery()
    outs = db.query(OutcomeRecord).join(sub, OutcomeRecord.id == sub.c.mid).all()
    outcomes = {
        "satisfaction_avg": round(sum(o.satisfaction or 0 for o in outs) / len(outs), 1) if outs else 0,
        "unplanned_transfers": sum(o.unplanned_transfers or 0 for o in outs),
        "adverse_events": sum(o.adverse_events or 0 for o in outs),
        "readmissions": sum(o.readmissions or 0 for o in outs),
        "adherence_avg": round(sum(o.care_plan_adherence_pct or 0 for o in outs) / len(outs), 1) if outs else 0,
        "records": len(outs),
    }

    if mode == "live":
        rmap = latest_risk_map(db, data_source="device_stream")
    elif mode == "demo":
        rmap = latest_risk_map(db, data_source="monitoring_record")
    else:
        rmap = latest_risk_map(db)
    risk_dist = {"normal": 0, "review": 0, "urgent": 0}
    for r in rmap.values():
        risk_dist[r.risk_level] = risk_dist.get(r.risk_level, 0) + 1

    comps = [caregiver_competency(db, c) for c in db.query(Caregiver).all()]
    cg_buckets = [{"range": "<60", "count": sum(1 for c in comps if c["competency_score"] < 60)},
                  {"range": "60-74", "count": sum(1 for c in comps if 60 <= c["competency_score"] < 75)},
                  {"range": "75-89", "count": sum(1 for c in comps if 75 <= c["competency_score"] < 90)},
                  {"range": "90+", "count": sum(1 for c in comps if c["competency_score"] >= 90)}]

    # daily vital-sign aggregates in range
    day = func.date(VitalReading.recorded_at)
    rows = (db.query(day.label("d"), func.avg(VitalReading.hr), func.avg(VitalReading.spo2),
                     func.avg(VitalReading.sbp), func.avg(VitalReading.temp), func.avg(VitalReading.rr),
                     func.count(VitalReading.id))
            .filter(VitalReading.source.in_(sources), VitalReading.recorded_at >= since)
            .group_by(day).order_by(day).all())
    vital_trends = [{"date": r[0], "hr": round(r[1], 1) if r[1] is not None else None,
                     "spo2": round(r[2], 1) if r[2] is not None else None,
                     "sbp": round(r[3], 1) if r[3] is not None else None,
                     "temp": round(r[4], 2) if r[4] is not None else None,
                     "rr": round(r[5], 1) if r[5] is not None else None, "count": r[6]} for r in rows]

    aday = func.date(Alert.created_at)
    arows = (db.query(aday.label("d"), func.count(Alert.id)).filter(Alert.created_at >= since, alert_mode_filter)
             .group_by(aday).order_by(aday).all())
    alerts_series = [{"date": r[0], "count": r[1]} for r in arows]

    recent_alerts = db.query(Alert).filter(alert_mode_filter).order_by(Alert.created_at.desc()).limit(8).all()
    recent_incidents = db.query(Incident).order_by(Incident.occurred_at.desc()).limit(5).all()
    p_codes = {p.id: p.code for p in db.query(Patient.id, Patient.code).all()}

    return {
        "kpis": {
            "total_patients": total_patients, "monitored_patients": monitored,
            "total_caregivers": total_caregivers, "active_caregivers": active_caregivers,
            "total_equipment": total_equipment, "equipment_needing_attention": eq_attention,
            "patients_with_open_alerts": patients_with_alerts, "open_alerts": open_alerts.count(),
            "urgent_open_alerts": urgent_open,
            "avg_careproof_score": avg_score, "compliance_pct": compliance,
            "careproof_assessed": len(assessments), "gate_blocked": blocked,
        },
        "outcomes": outcomes,
        "risk_distribution": risk_dist,
        "risk_assessments": len(rmap),
        "score_distribution": bands,
        "equipment_status": [{"status": k, "count": v} for k, v in sorted(eq_status.items())],
        "caregiver_overview": {"mean_competency": round(sum(c["competency_score"] for c in comps) / len(comps), 1) if comps else 0,
                               "total": len(comps), "buckets": cg_buckets},
        "vital_trends": vital_trends,
        "alerts_series": alerts_series,
        "recent_alerts": [{**alert_dict(a), "patient_code": p_codes.get(a.patient_id)} for a in recent_alerts],
        "recent_incidents": [{"id": i.id, "code": i.code, "patient_code": p_codes.get(i.patient_id),
                              "category": i.category, "severity": i.severity, "occurred_at": i.occurred_at.isoformat() + "Z",
                              "escalation_status": i.escalation_status} for i in recent_incidents],
        "mode": {
            "mode": mode, "sources": list(sources), "as_of": as_of.isoformat() + "Z",
            "readings_in_range": readings_in_range, "is_simulated": True,
            "live_available": db.query(VitalReading).filter(VitalReading.source.in_(LIVE_SOURCES)).count() > 0,
            "notice": DATASET_NOTICE,
        },
        "range_days": days, "generated_at": now.isoformat() + "Z",
    }


@router.get("/notifications")
def notifications(user=Depends(get_current_user), db: Session = Depends(get_db)):
    alerts = db.query(Alert).filter(Alert.status == "open").order_by(Alert.created_at.desc()).limit(20).all()
    p_codes = {p.id: p.code for p in db.query(Patient.id, Patient.code).all()}
    return {
        "open_count": len(alerts),
        "items": [{"id": a.id, "kind": "alert", "level": a.level, "title": a.title, "patient_code": p_codes.get(a.patient_id),
                   "created_at": a.created_at.isoformat() + "Z", "status": a.status} for a in alerts],
    }
