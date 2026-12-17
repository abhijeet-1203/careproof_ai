"""Shared query helpers."""
from typing import Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..models import RiskAssessment, CareProofAssessment, VitalReading
from ..security import utcnow

DEMO_SOURCES = ("monitoring_record",)
LIVE_SOURCES = ("device_stream", "manual", "device_api")


ALL_SOURCES = DEMO_SOURCES + LIVE_SOURCES


def sources_for_mode(mode: Optional[str]):
    """'demo' -> baseline archive only, 'live' -> live sources only, anything else ('all'/None) -> both."""
    if mode == "live":
        return LIVE_SOURCES
    if mode == "demo":
        return DEMO_SOURCES
    return ALL_SOURCES


def latest_risk_map(db: Session, patient_ids=None, data_source: Optional[str] = None) -> Dict[int, RiskAssessment]:
    sub = db.query(RiskAssessment.patient_id, func.max(RiskAssessment.id).label("mid"))
    if patient_ids is not None:
        if not patient_ids:
            return {}
        sub = sub.filter(RiskAssessment.patient_id.in_(list(patient_ids)))
    if data_source:
        sub = sub.filter(RiskAssessment.data_source == data_source)
    sub = sub.group_by(RiskAssessment.patient_id).subquery()
    rows = db.query(RiskAssessment).join(sub, RiskAssessment.id == sub.c.mid).all()
    return {r.patient_id: r for r in rows}


def latest_assessment_map(db: Session, patient_ids=None) -> Dict[int, CareProofAssessment]:
    sub = db.query(CareProofAssessment.patient_id, func.max(CareProofAssessment.id).label("mid"))
    if patient_ids is not None:
        if not patient_ids:
            return {}
        sub = sub.filter(CareProofAssessment.patient_id.in_(list(patient_ids)))
    sub = sub.group_by(CareProofAssessment.patient_id).subquery()
    rows = db.query(CareProofAssessment).join(sub, CareProofAssessment.id == sub.c.mid).all()
    return {r.patient_id: r for r in rows}


def risk_dict(r: RiskAssessment) -> dict:
    return {
        "id": r.id, "patient_id": r.patient_id, "assessed_at": r.assessed_at.isoformat() + "Z",
        "risk_level": r.risk_level, "risk_score": r.risk_score, "class_probabilities": r.class_probabilities or {},
        "anomaly_score": r.anomaly_score, "is_anomaly": r.is_anomaly, "anomaly_count": r.anomaly_count,
        "trend_direction": r.trend_direction, "trend_details": r.trend_details or {},
        "missingness": r.missingness or {}, "top_factors": r.top_factors or [],
        "window_start": r.window_start.isoformat() + "Z" if r.window_start else None,
        "window_end": r.window_end.isoformat() + "Z" if r.window_end else None,
        "data_source": r.data_source, "model_version": r.model_version, "is_simulated": r.is_simulated,
    }


def reading_dict(r: VitalReading) -> dict:
    return {
        "id": r.id, "patient_id": r.patient_id,
        "recorded_at": r.recorded_at.isoformat() + "Z", "received_at": r.received_at.isoformat() + "Z",
        "hr": r.hr, "spo2": r.spo2, "sbp": r.sbp, "dbp": r.dbp, "temp": r.temp, "rr": r.rr,
        "glucose": r.glucose, "source": r.source, "is_simulated": r.is_simulated, "device_id": r.device_id,
        "quality_status": r.quality_status, "quality_flags": r.quality_flags or [],
        "scenario": r.scenario, "simulated_label": r.simulated_label,
    }


def alert_dict(a) -> dict:
    return {
        "id": a.id, "patient_id": a.patient_id, "reading_id": a.reading_id, "level": a.level, "title": a.title,
        "reason": a.reason, "data_used": a.data_used or {}, "status": a.status, "source": a.source,
        "acknowledged_by": a.acknowledged_by, "acknowledged_at": a.acknowledged_at.isoformat() + "Z" if a.acknowledged_at else None,
        "resolved_by": a.resolved_by, "resolved_at": a.resolved_at.isoformat() + "Z" if a.resolved_at else None,
        "resolution_note": a.resolution_note, "created_at": a.created_at.isoformat() + "Z",
    }
