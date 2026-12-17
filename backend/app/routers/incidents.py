from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Incident, Patient, User
from ..schemas import IncidentCreate, IncidentUpdate
from ..deps import get_current_user, require_roles, visible_patients_query, can_access_patient
from ..security import utcnow
from ..audit import log_action

router = APIRouter(prefix="/api/incidents", tags=["incidents"])

CATEGORIES = ["abnormal_reading", "delayed_escalation", "medication_error", "equipment_malfunction",
              "infection_control_failure", "caregiver_absence", "patient_fall", "missing_monitoring_data"]
STATUSES = ["open", "acknowledged", "escalated", "under_investigation", "resolved", "closed"]
SEVERITIES = ["low", "medium", "high", "critical"]


def inc_dict(i: Incident, patient_code=None) -> dict:
    return {"id": i.id, "code": i.code, "patient_id": i.patient_id, "patient_code": patient_code,
            "category": i.category, "occurred_at": i.occurred_at.isoformat() + "Z", "severity": i.severity,
            "description": i.description, "reported_by": i.reported_by, "action_taken": i.action_taken,
            "escalation_status": i.escalation_status, "resolution": i.resolution, "root_cause": i.root_cause,
            "preventive_action": i.preventive_action, "closed_by": i.closed_by,
            "closed_at": i.closed_at.isoformat() + "Z" if i.closed_at else None,
            "created_at": i.created_at.isoformat() + "Z"}


def _codes(db):
    return {p.id: p.code for p in db.query(Patient.id, Patient.code).all()}


@router.get("")
def list_incidents(status: str = "", category: str = "", severity: str = "", patient_id: int = None,
                   search: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Incident)
    if status:
        q = q.filter(Incident.escalation_status == status)
    if category:
        q = q.filter(Incident.category == category)
    if severity:
        q = q.filter(Incident.severity == severity)
    if patient_id:
        q = q.filter(Incident.patient_id == patient_id)
    rows = q.order_by(Incident.occurred_at.desc()).limit(300).all()
    codes = _codes(db)
    out = [inc_dict(i, codes.get(i.patient_id)) for i in rows]
    if search:
        s = search.lower()
        out = [i for i in out if s in (i["code"] + " " + (i["patient_code"] or "") + " " + i["description"] + " " + i["category"]).lower()]
    return out


@router.get("/analytics")
def analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Incident).all()
    now = utcnow()
    by_cat, by_sev, by_status, by_day = {}, {}, {}, {}
    repeat = {}
    closed_durations = []
    for i in rows:
        by_cat[i.category] = by_cat.get(i.category, 0) + 1
        by_sev[i.severity] = by_sev.get(i.severity, 0) + 1
        by_status[i.escalation_status] = by_status.get(i.escalation_status, 0) + 1
        if i.occurred_at >= now - timedelta(days=30):
            d = i.occurred_at.date().isoformat()
            by_day[d] = by_day.get(d, 0) + 1
        key = (i.patient_id, i.category)
        repeat[key] = repeat.get(key, 0) + 1
        if i.closed_at and i.occurred_at:
            closed_durations.append((i.closed_at - i.occurred_at).total_seconds() / 3600.0)
    codes = _codes(db)
    repeated = [{"patient_id": pid, "patient_code": codes.get(pid), "category": cat, "count": n}
                for (pid, cat), n in repeat.items() if n >= 2]
    repeated.sort(key=lambda x: -x["count"])
    return {"total": len(rows), "open": sum(1 for i in rows if i.escalation_status in ("open", "acknowledged", "escalated", "under_investigation")),
            "closed": sum(1 for i in rows if i.escalation_status in ("resolved", "closed")),
            "by_category": by_cat, "by_severity": by_sev, "by_status": by_status,
            "series_30d": [{"date": k, "count": v} for k, v in sorted(by_day.items())],
            "repeated": repeated[:20],
            "avg_hours_to_close": round(sum(closed_durations) / len(closed_durations), 1) if closed_durations else None}


@router.post("", status_code=201)
def create_incident(body: IncidentCreate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role not in ("admin", "doctor", "nurse", "caregiver"):
        raise HTTPException(status_code=403, detail="This role cannot report incidents")
    if body.category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"category must be one of {', '.join(CATEGORIES)}")
    if body.severity not in SEVERITIES:
        raise HTTPException(status_code=400, detail=f"severity must be one of {', '.join(SEVERITIES)}")
    if body.patient_id is not None:
        p = db.query(Patient).filter(Patient.id == body.patient_id).first()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        if not can_access_patient(db, user, p):
            raise HTTPException(status_code=403, detail="Patient is not assigned to you")
    occurred = utcnow()
    if body.occurred_at:
        try:
            occurred = datetime.fromisoformat(body.occurred_at.replace("Z", "").replace("+00:00", ""))
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid occurred_at (ISO 8601)")
    last = db.query(Incident).order_by(Incident.id.desc()).first()
    num = 1
    if last and last.code.startswith("CP-INC-"):
        try:
            num = int(last.code.split("-")[-1]) + 1
        except ValueError:
            pass
    inc = Incident(code=f"CP-INC-{num:03d}", patient_id=body.patient_id, category=body.category,
                   occurred_at=occurred, severity=body.severity, description=body.description,
                   reported_by=body.reported_by or f"{user.name} ({user.role})", action_taken=body.action_taken,
                   escalation_status="open")
    db.add(inc); db.flush()
    log_action(db, user, "incident_reported", "incident", inc.id, f"{inc.code} {inc.category}",
               request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(inc)
    return inc_dict(inc, _codes(db).get(inc.patient_id))


@router.get("/{incident_id}")
def get_incident(incident_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    i = db.query(Incident).filter(Incident.id == incident_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident not found")
    return inc_dict(i, _codes(db).get(i.patient_id))


@router.patch("/{incident_id}")
def update_incident(incident_id: int, body: IncidentUpdate, request: Request, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    i = db.query(Incident).filter(Incident.id == incident_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident not found")
    data = body.model_dump(exclude_unset=True)
    target_status = data.get("escalation_status")
    if user.role in ("nurse", "caregiver"):
        if set(data.keys()) - {"escalation_status"}:
            raise HTTPException(status_code=403, detail="Nurses/caregivers may only acknowledge incidents")
        if target_status not in (None, "acknowledged"):
            raise HTTPException(status_code=403, detail="Only an administrator or doctor can change the investigation workflow")
    if user.role == "researcher":
        raise HTTPException(status_code=403, detail="Researchers have read-only access to incidents")
    if target_status is not None and target_status not in STATUSES:
        raise HTTPException(status_code=400, detail=f"status must be one of {', '.join(STATUSES)}")
    if "severity" in data and data["severity"] not in SEVERITIES:
        raise HTTPException(status_code=400, detail="invalid severity")
    for k, v in data.items():
        setattr(i, k, v)
    if target_status in ("resolved", "closed") and not i.resolution:
        raise HTTPException(status_code=400, detail="A resolution is required before resolving or closing an incident")
    if target_status == "closed":
        if not i.root_cause or not i.preventive_action:
            raise HTTPException(status_code=400, detail="Root cause and preventive action are required to close an incident")
        i.closed_by = f"{user.name} ({user.role})"
        i.closed_at = utcnow()
    if target_status and target_status not in ("closed",):
        i.closed_by = None
        i.closed_at = None
    log_action(db, user, "incident_updated", "incident", i.id, f"{i.code} status={i.escalation_status}",
               request.client.host if request.client else None, commit=False)
    db.commit()
    return inc_dict(i, _codes(db).get(i.patient_id))
