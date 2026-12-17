from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, desc
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import (Patient, VitalReading, CareProcessRecord, Incident, OutcomeRecord, Equipment, User,
                      Caregiver, CareProofAssessment, RiskAssessment, Alert)
from ..schemas import PatientCreate, PatientUpdate, ReadingCreate, CareRecordCreate
from ..deps import get_current_user, require_roles, assert_patient_access, visible_patients_query, caregiver_for_user
from ..serializers import patient_dict
from ..security import utcnow
from ..audit import log_action
from ..ml.features import simulated_label, PARAMS
from ..ml.predict import analyze_patient
from ..services.early_warning import get_config, evaluate_reading
from ..services.competency import caregiver_competency
from ..realtime.ws_manager import manager
from .helpers import (sources_for_mode, latest_risk_map, latest_assessment_map, risk_dict, reading_dict,
                      alert_dict)

router = APIRouter(prefix="/api/patients", tags=["patients"])

FREQ = {"q4h": 6, "q6h": 4, "q8h": 3, "daily": 1}


def _get_patient(db: Session, pid: int) -> Patient:
    p = db.query(Patient).filter(Patient.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    return p


def _parse_dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "").replace("+00:00", ""))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid datetime format (use ISO 8601)")


@router.get("")
def list_patients(search: str = "", status: str = "", monitoring_status: str = "", limit: int = 200,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = visible_patients_query(db, user).filter(Patient.is_active == True)  # noqa: E712
    if search:
        s = f"%{search.lower()}%"
        q = q.filter((func.lower(Patient.name).like(s)) | (func.lower(Patient.code).like(s)) |
                     (func.lower(Patient.medical_history).like(s)))
    if monitoring_status:
        q = q.filter(Patient.monitoring_status == monitoring_status)
    if status == "inactive":
        q = q.filter(Patient.is_active == False)  # noqa: E712
    pats = q.order_by(Patient.id).limit(min(500, max(1, limit))).all()
    ids = [p.id for p in pats]
    rmap = latest_risk_map(db, patient_ids=ids)
    amap = latest_assessment_map(db, patient_ids=ids)
    alert_counts = dict(db.query(Alert.patient_id, func.count(Alert.id)).filter(
        Alert.patient_id.in_(ids), Alert.status == "open").group_by(Alert.patient_id).all()) if ids else {}
    last_reads = {}
    if ids:
        sub = db.query(VitalReading.patient_id, func.max(VitalReading.recorded_at).label("t")).filter(
            VitalReading.patient_id.in_(ids)).group_by(VitalReading.patient_id).subquery()
        for pid, t in db.query(sub.c.patient_id, sub.c.t).all():
            last_reads[pid] = t
    out = []
    for p in pats:
        d = patient_dict(p, user, db)
        r = rmap.get(p.id)
        a = amap.get(p.id)
        d["latest_risk"] = r.risk_level if r else None
        d["latest_risk_score"] = r.risk_score if r else None
        d["latest_reading_at"] = last_reads.get(p.id).isoformat() + "Z" if last_reads.get(p.id) else None
        d["open_alerts"] = alert_counts.get(p.id, 0)
        d["careproof_score"] = a.total_score if a else None
        d["gate_status"] = a.gate_status if a else None
        out.append(d)
    return out


@router.post("", status_code=201)
def create_patient(body: PatientCreate, request: Request, user: User = Depends(require_roles("admin", "doctor")),
                   db: Session = Depends(get_db)):
    last = db.query(Patient).order_by(Patient.id.desc()).first()
    next_num = 101
    if last and last.code.startswith("CP-P"):
        try:
            next_num = max(101, int(last.code.split("-")[-1].lstrip("P")) + 1)
        except ValueError:
            pass
    freq = body.monitoring_frequency if body.monitoring_frequency in FREQ else "q6h"
    b = body.baseline_vitals or {}
    if not b:
        b = {"hr": 78, "spo2": 96, "sbp": 126, "dbp": 78, "temp": 36.7, "rr": 16}
    p = Patient(code=f"CP-P{next_num:03d}", name=body.name, age=body.age, gender=body.gender,
                medical_history=body.medical_history, conditions=body.conditions,
                assigned_nurse_id=body.assigned_nurse_id, assigned_caregiver_id=body.assigned_caregiver_id,
                start_date=_parse_dt(body.start_date).date() if body.start_date else utcnow().date(),
                care_plan=body.care_plan, required_equipment=body.required_equipment,
                monitoring_frequency=freq, readings_per_day=FREQ[freq], baseline_vitals=b,
                monitoring_status=body.monitoring_status, is_active=True, tier="average")
    db.add(p); db.flush()
    log_action(db, user, "patient_created", "patient", p.id, f"{p.code}", request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(p)
    return patient_dict(p, user, db)


@router.get("/{patient_id}")
def get_patient(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    d = patient_dict(p, user, db)
    rmap = latest_risk_map(db, [p.id])
    amap = latest_assessment_map(db, [p.id])
    d["latest_risk"] = risk_dict(rmap[p.id]) if p.id in rmap else None
    if p.id in amap:
        a = amap[p.id]
        d["careproof"] = {"id": a.id, "total_score": a.total_score, "gate_status": a.gate_status,
                          "score_band": a.score_band, "assessed_at": a.assessed_at.isoformat() + "Z",
                          "evidence_completeness": a.evidence_completeness}
    else:
        d["careproof"] = None
    o = db.query(OutcomeRecord).filter(OutcomeRecord.patient_id == p.id).order_by(OutcomeRecord.recorded_at.desc()).first()
    d["outcome"] = {"satisfaction": o.satisfaction, "adverse_events": o.adverse_events,
                    "unplanned_transfers": o.unplanned_transfers, "readmissions": o.readmissions,
                    "care_plan_adherence_pct": o.care_plan_adherence_pct,
                    "recorded_at": o.recorded_at.isoformat() + "Z"} if o else None
    d["equipment_count"] = db.query(Equipment).filter(Equipment.patient_id == p.id, Equipment.status != "retired").count()
    d["incident_count"] = db.query(Incident).filter(Incident.patient_id == p.id).count()
    return d


@router.patch("/{patient_id}")
def update_patient(patient_id: int, body: PatientUpdate, request: Request,
                   user: User = Depends(require_roles("admin", "doctor")), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    data = body.model_dump(exclude_unset=True)
    if "monitoring_frequency" in data:
        if data["monitoring_frequency"] not in FREQ:
            raise HTTPException(status_code=400, detail="monitoring_frequency must be q4h, q6h, q8h or daily")
        p.readings_per_day = FREQ[data["monitoring_frequency"]]
    for k, v in data.items():
        setattr(p, k, v)
    log_action(db, user, "patient_updated", "patient", p.id, f"fields={','.join(data.keys())}",
               request.client.host if request.client else None, commit=False)
    db.commit()
    return patient_dict(p, user, db)


@router.delete("/{patient_id}")
def deactivate_patient(patient_id: int, request: Request, user: User = Depends(require_roles("admin")),
                       db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    p.is_active = False
    p.monitoring_status = "discharged"
    log_action(db, user, "patient_deactivated", "patient", p.id, p.code,
               request.client.host if request.client else None, commit=False)
    db.commit()
    return {"ok": True, "message": "Patient record deactivated (soft delete)."}


@router.get("/{patient_id}/vitals")
def patient_vitals(patient_id: int, days: int = Query(7, ge=1, le=90), mode: str = "all",
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    q = db.query(VitalReading).filter(VitalReading.patient_id == p.id)
    if mode in ("demo", "live"):
        q = q.filter(VitalReading.source.in_(sources_for_mode(mode)))
    if days < 90:
        anchor = db.query(func.max(VitalReading.recorded_at)).filter(VitalReading.patient_id == p.id).scalar()
        anchor = anchor or utcnow()
        q = q.filter(VitalReading.recorded_at >= anchor - timedelta(days=days))
    rows = q.order_by(VitalReading.recorded_at).limit(4000).all()
    return {"patient_id": p.id, "count": len(rows), "readings": [reading_dict(r) for r in rows],
            "baseline": p.baseline_vitals or {}}


@router.post("/{patient_id}/vitals", status_code=201)
def add_vital(patient_id: int, body: ReadingCreate, request: Request, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    if user.role not in ("admin", "doctor", "nurse", "caregiver"):
        raise HTTPException(status_code=403, detail="This role cannot record observations")
    if user.role == "caregiver":
        cg = caregiver_for_user(db, user)
        if not cg or p.assigned_caregiver_id != cg.id:
            raise HTTPException(status_code=403, detail="Patient not assigned to you")
    vals = {k: getattr(body, k) for k in PARAMS}
    if all(v is None for v in vals.values()):
        raise HTTPException(status_code=400, detail="At least one vital-sign parameter is required")
    recorded_at = _parse_dt(body.recorded_at) or utcnow()
    if recorded_at > utcnow() + timedelta(minutes=5):
        raise HTTPException(status_code=400, detail="recorded_at cannot be in the future")
    now = utcnow()
    r = VitalReading(patient_id=p.id, recorded_at=recorded_at, received_at=now, **vals, source="manual",
                     is_simulated=False, device_id=body.device_id, quality_status="valid", quality_flags=[],
                     scenario="manual_entry", simulated_label=simulated_label(vals, p.baseline_vitals or {}))
    db.add(r); db.flush()
    log_action(db, user, "observation_recorded", "patient", p.id, f"reading={r.id} source=manual",
               request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(r)

    # rule-based early warning
    cfg = get_config(db)
    freshness_min = max(0.0, (now - r.recorded_at).total_seconds() / 60.0)
    ev = evaluate_reading({**vals, "recorded_at": r.recorded_at.isoformat() + "Z", "received_at": now.isoformat() + "Z"},
                          p.baseline_vitals or {}, cfg, freshness_minutes=freshness_min)
    alert_out = None
    if ev["level"] in ("review_required", "urgent_escalation"):
        level = ev["level"]
        dup = db.query(Alert).filter(Alert.patient_id == p.id, Alert.level == level, Alert.status.in_(["open", "acknowledged"]),
                                     Alert.created_at >= now - timedelta(minutes=60)).first()
        if dup is None:
            alert = Alert(patient_id=p.id, reading_id=r.id, level=level,
                          title=f"Early-warning signal: {p.code} - {level.replace('_', ' ')}",
                          reason="; ".join(ev["reasons"][:5]),
                          data_used={"values": vals, "baseline": p.baseline_vitals, "recorded_at": r.recorded_at.isoformat() + "Z",
                                     "freshness_minutes": round(freshness_min, 1), "data_source": "manual",
                                     "disclaimer": "Operational decision-support signal. Not a diagnosis."},
                          source="rule_engine", created_at=now)
            db.add(alert); db.commit(); db.refresh(alert)
            alert_out = {"id": alert.id, "level": alert.level, "title": alert.title, "reason": alert.reason}
    # ML re-analysis for the patient
    risk = None
    try:
        risk = analyze_patient(db, p, store=True, create_alert=True)
    except Exception as e:
        risk = {"error": str(e)}
    manager.push_threadsafe({"type": "vital_update", "data": {
        "patient_id": p.id, "patient_code": p.code, "reading_id": r.id,
        "recorded_at": r.recorded_at.isoformat() + "Z", "received_at": r.received_at.isoformat() + "Z",
        "values": vals, "source": "manual", "is_simulated": False,
        "risk": {"risk_level": risk.get("risk_level"), "risk_score": risk.get("risk_score")} if isinstance(risk, dict) else None,
        "alert": alert_out, "early_warning": {"level": ev["level"], "reasons": ev["reasons"]},
    }})
    return {"reading": reading_dict(r), "early_warning": ev, "alert": alert_out,
            "risk": {k: risk.get(k) for k in ("risk_level", "risk_score", "class_probabilities", "trend_direction", "top_factors")} if isinstance(risk, dict) else risk}


@router.get("/{patient_id}/care-records")
def list_care_records(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    rows = db.query(CareProcessRecord).filter(CareProcessRecord.patient_id == p.id).order_by(CareProcessRecord.recorded_at.desc()).limit(60).all()
    return [{"id": r.id, "recorded_at": r.recorded_at.isoformat() + "Z", "caregiver_id": r.caregiver_id,
             "patient_id_verified": r.patient_id_verified, "infection_prevention_followed": r.infection_prevention_followed,
             "med_admin_documented": r.med_admin_documented, "emergency_kit_checked": r.emergency_kit_checked,
             "safety_checklist_pct": r.safety_checklist_pct, "documentation_complete": r.documentation_complete,
             "source": r.source} for r in rows]


@router.post("/{patient_id}/care-records", status_code=201)
def add_care_record(patient_id: int, body: CareRecordCreate, request: Request, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    if user.role not in ("admin", "doctor", "nurse", "caregiver"):
        raise HTTPException(status_code=403, detail="This role cannot add care documentation")
    cg = caregiver_for_user(db, user) if user.role == "caregiver" else None
    rec = CareProcessRecord(patient_id=p.id, caregiver_id=cg.id if cg else p.assigned_caregiver_id,
                            recorded_at=utcnow(), patient_id_verified=body.patient_id_verified,
                            infection_prevention_followed=body.infection_prevention_followed,
                            med_admin_documented=body.med_admin_documented,
                            emergency_kit_checked=body.emergency_kit_checked,
                            safety_checklist_pct=body.safety_checklist_pct,
                            documentation_complete=body.documentation_complete, source="manual")
    db.add(rec); db.flush()
    log_action(db, user, "care_documentation_added", "patient", p.id, f"care_record={rec.id}",
               request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(rec)
    return {"id": rec.id, "ok": True, "message": "Care documentation recorded."}


@router.get("/{patient_id}/risk")
def patient_risk(patient_id: int, limit: int = 20, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    rows = db.query(RiskAssessment).filter(RiskAssessment.patient_id == p.id).order_by(RiskAssessment.assessed_at.desc()).limit(min(100, limit)).all()
    return {"patient_id": p.id, "count": len(rows), "assessments": [risk_dict(r) for r in rows]}


@router.get("/{patient_id}/incidents")
def patient_incidents(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    rows = db.query(Incident).filter(Incident.patient_id == p.id).order_by(Incident.occurred_at.desc()).all()
    return [{"id": i.id, "code": i.code, "category": i.category, "occurred_at": i.occurred_at.isoformat() + "Z",
             "severity": i.severity, "description": i.description, "reported_by": i.reported_by,
             "action_taken": i.action_taken, "escalation_status": i.escalation_status,
             "resolution": i.resolution, "root_cause": i.root_cause, "preventive_action": i.preventive_action,
             "closed_by": i.closed_by, "closed_at": i.closed_at.isoformat() + "Z" if i.closed_at else None} for i in rows]


@router.get("/{patient_id}/assessment")
def patient_assessment(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    a = db.query(CareProofAssessment).filter(CareProofAssessment.patient_id == p.id).order_by(CareProofAssessment.assessed_at.desc()).first()
    if not a:
        return {"assessment": None}
    return {"assessment": {
        "id": a.id, "patient_id": a.patient_id, "assessed_at": a.assessed_at.isoformat() + "Z",
        "period_start": str(a.period_start), "period_end": str(a.period_end), "total_score": a.total_score,
        "max_score": a.max_score, "pillar_scores": a.pillar_scores, "indicator_scores": a.indicator_scores,
        "evidence_completeness": a.evidence_completeness, "critical_failures": a.critical_failures,
        "gate_status": a.gate_status, "score_band": a.score_band, "recommendations": a.recommendations,
        "methodology_version": a.methodology_version, "data_source": a.data_source, "created_by": a.created_by}}


@router.get("/{patient_id}/alerts")
def patient_alerts(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    rows = db.query(Alert).filter(Alert.patient_id == p.id).order_by(Alert.created_at.desc()).limit(50).all()
    return [alert_dict(a) for a in rows]


@router.get("/{patient_id}/equipment")
def patient_equipment(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    rows = db.query(Equipment).filter(Equipment.patient_id == p.id).order_by(Equipment.code).all()
    return [{"id": e.id, "code": e.code, "name": e.name, "category": e.category, "manufacturer": e.manufacturer,
             "model": e.model, "serial_number": e.serial_number, "status": e.status, "condition": e.condition,
             "calibration_due": str(e.calibration_due) if e.calibration_due else None,
             "next_maintenance": str(e.next_maintenance) if e.next_maintenance else None,
             "last_inspection": str(e.last_inspection) if e.last_inspection else None} for e in rows]


@router.get("/{patient_id}/caregivers")
def patient_caregivers(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    cg = db.query(Caregiver).filter(Caregiver.id == p.assigned_caregiver_id).first() if p.assigned_caregiver_id else None
    nurse = db.query(User).filter(User.id == p.assigned_nurse_id).first() if p.assigned_nurse_id else None
    return {
        "caregiver": caregiver_competency(db, cg) if cg else None,
        "nurse": {"id": nurse.id, "name": nurse.name, "email": nurse.email, "role": nurse.role} if nurse else None,
    }


@router.get("/{patient_id}/outcomes")
def patient_outcomes(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_patient(db, patient_id)
    assert_patient_access(db, user, p)
    rows = db.query(OutcomeRecord).filter(OutcomeRecord.patient_id == p.id).order_by(OutcomeRecord.recorded_at.desc()).all()
    return [{"id": o.id, "period_start": str(o.period_start), "period_end": str(o.period_end),
             "satisfaction": o.satisfaction, "adverse_events": o.adverse_events,
             "unplanned_transfers": o.unplanned_transfers, "readmissions": o.readmissions,
             "care_plan_adherence_pct": o.care_plan_adherence_pct, "continuity_notes": o.continuity_notes,
             "recorded_at": o.recorded_at.isoformat() + "Z"} for o in rows]
