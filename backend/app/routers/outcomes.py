from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import OutcomeRecord, Patient, Caregiver, Equipment, User
from ..schemas import OutcomeCreate
from ..deps import get_current_user, require_roles
from ..security import utcnow
from ..audit import log_action
from .helpers import latest_assessment_map

router = APIRouter(prefix="/api/outcomes", tags=["outcomes"])

NOTE = ("Associations shown here are descriptive only. A higher CareProof score is not evidence of causing better "
        "outcomes; no causal claim is supported.")


def _latest_outcomes(db: Session):
    sub = db.query(OutcomeRecord.patient_id, func.max(OutcomeRecord.id).label("mid")).group_by(OutcomeRecord.patient_id).subquery()
    return {o.patient_id: o for o in db.query(OutcomeRecord).join(sub, OutcomeRecord.id == sub.c.mid).all()}


def _agg(rows):
    if not rows:
        return {"n": 0, "satisfaction": None, "adherence": None, "adverse_events": 0, "unplanned_transfers": 0, "readmissions": 0}
    return {"n": len(rows), "satisfaction": round(sum(r.satisfaction or 0 for r in rows) / len(rows), 1),
            "adherence": round(sum(r.care_plan_adherence_pct or 0 for r in rows) / len(rows), 1),
            "adverse_events": sum(r.adverse_events or 0 for r in rows),
            "unplanned_transfers": sum(r.unplanned_transfers or 0 for r in rows),
            "readmissions": sum(r.readmissions or 0 for r in rows)}


@router.get("/summary")
def outcomes_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    outs = list(_latest_outcomes(db).values())
    agg = _agg(outs)
    amap = latest_assessment_map(db)
    band_rows = []
    pats = {p.id: p for p in db.query(Patient).all()}
    by_band = {}
    for o in outs:
        a = amap.get(o.patient_id)
        if not a:
            continue
        if a.gate_status == "blocked":
            b = "Critical gate blocked"
        elif a.total_score >= 85:
            b = "Band A (>=85)"
        elif a.total_score >= 70:
            b = "Band B (70-84)"
        else:
            b = "Band C (<70)"
        by_band.setdefault(b, []).append(o)
    for b, rows in sorted(by_band.items()):
        band_rows.append({"band": b, **_agg(rows)})
    return {"summary": agg, "total_patients_with_outcomes": len(outs), "by_quality_band": band_rows,
            "note": NOTE,
            "definitions": {"satisfaction": "patient-reported satisfaction 0-10", "adherence": "care-plan adherence %",
                            "adverse_events": "documented adverse events (count)", "unplanned_transfers": "unplanned hospital transfers (count)"}}


@router.get("/compare")
def outcomes_compare(dimension: str = "quality_level", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    outs = _latest_outcomes(db)
    pats = {p.id: p for p in db.query(Patient).all()}
    amap = latest_assessment_map(db)
    groups = {}
    if dimension == "patient":
        for pid, o in outs.items():
            p = pats.get(pid)
            groups[f"{p.code if p else pid}"] = [o]
    elif dimension == "caregiver":
        cgs = {c.id: c for c in db.query(Caregiver).all()}
        for pid, o in outs.items():
            p = pats.get(pid)
            key = cgs[p.assigned_caregiver_id].code + " · " + cgs[p.assigned_caregiver_id].role if p and p.assigned_caregiver_id in cgs else "Unassigned"
            groups.setdefault(key, []).append(o)
    elif dimension == "equipment_category":
        cats = {}
        for e in db.query(Equipment).filter(Equipment.patient_id.isnot(None), Equipment.status != "retired").all():
            cats.setdefault(e.patient_id, set()).add(e.category)
        for pid, o in outs.items():
            for c in (cats.get(pid) or {"no equipment"}):
                groups.setdefault(c, []).append(o)
    else:  # quality_level
        for pid, o in outs.items():
            a = amap.get(pid)
            if not a:
                key = "Not assessed"
            elif a.gate_status == "blocked":
                key = "Critical gate blocked"
            elif a.total_score >= 85:
                key = "Band A (>=85)"
            elif a.total_score >= 70:
                key = "Band B (70-84)"
            else:
                key = "Band C (<70)"
            groups.setdefault(key, []).append(o)
    rows = [{"group": k, **_agg(v)} for k, v in sorted(groups.items(), key=lambda kv: kv[0])]
    return {"dimension": dimension, "rows": rows, "note": NOTE,
            "caveat": "Group sizes differ; small groups are unstable. Observational comparison only."}


@router.get("/records")
def outcome_records(patient_id: int = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(OutcomeRecord)
    if patient_id:
        q = q.filter(OutcomeRecord.patient_id == patient_id)
    rows = q.order_by(OutcomeRecord.recorded_at.desc()).limit(200).all()
    return [{"id": o.id, "patient_id": o.patient_id, "period_start": str(o.period_start), "period_end": str(o.period_end),
             "satisfaction": o.satisfaction, "adverse_events": o.adverse_events,
             "unplanned_transfers": o.unplanned_transfers, "readmissions": o.readmissions,
             "care_plan_adherence_pct": o.care_plan_adherence_pct, "recorded_at": o.recorded_at.isoformat() + "Z"} for o in rows]


@router.post("", status_code=201)
def add_outcome(body: OutcomeCreate, request: Request, user: User = Depends(require_roles("admin", "doctor")),
                db: Session = Depends(get_db)):
    p = db.query(Patient).filter(Patient.id == body.patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    now = utcnow()
    o = OutcomeRecord(patient_id=p.id, period_start=(now - timedelta(days=30)).date(), period_end=now.date(),
                      satisfaction=body.satisfaction, adverse_events=body.adverse_events,
                      unplanned_transfers=body.unplanned_transfers, readmissions=body.readmissions,
                      care_plan_adherence_pct=body.care_plan_adherence_pct, continuity_notes=body.continuity_notes,
                      recorded_at=now)
    db.add(o); db.flush()
    log_action(db, user, "outcome_recorded", "patient", p.id, f"outcome={o.id}",
               request.client.host if request.client else None, commit=False)
    db.commit()
    return {"id": o.id, "ok": True}
