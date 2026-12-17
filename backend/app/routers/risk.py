from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Patient, RiskAssessment, User
from ..deps import get_current_user, require_roles, visible_patients_query, assert_patient_access
from ..audit import log_action
from ..ml.predict import analyze_patient, get_metadata
from .helpers import latest_risk_map, risk_dict

router = APIRouter(prefix="/api/risk", tags=["risk"])


@router.get("/models")
def models_metadata(user: User = Depends(get_current_user)):
    meta = get_metadata()
    return meta


@router.get("/summary")
def risk_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pats = visible_patients_query(db, user).all()
    codes = {p.id: p for p in pats}
    rmap = latest_risk_map(db, patient_ids=[p.id for p in pats], data_source="monitoring_record")
    dist = {"normal": 0, "review": 0, "urgent": 0}
    for r in rmap.values():
        dist[r.risk_level] = dist.get(r.risk_level, 0) + 1
    items = []
    for pid, r in rmap.items():
        p = codes.get(pid)
        if not p:
            continue
        items.append({"patient_id": pid, "code": p.code,
                      "name": "De-identified participant" if user.role == "researcher" else p.name,
                      "risk_level": r.risk_level, "risk_score": r.risk_score, "trend_direction": r.trend_direction,
                      "is_anomaly": r.is_anomaly, "assessed_at": r.assessed_at.isoformat() + "Z",
                      "top_factor": (r.top_factors or [{}])[0].get("label") if r.top_factors else None})
    items.sort(key=lambda x: -(x["risk_score"] or 0))
    return {"distribution": dist, "assessed_patients": len(rmap), "total_patients": len(pats),
            "urgent": [i for i in items if i["risk_level"] == "urgent"],
            "review": [i for i in items if i["risk_level"] == "review"],
            "latest": items[:60]}


@router.get("/assessments")
def list_assessments(patient_id: int = None, limit: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(RiskAssessment)
    if patient_id:
        p = db.query(Patient).filter(Patient.id == patient_id).first()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        assert_patient_access(db, user, p)
        q = q.filter(RiskAssessment.patient_id == patient_id)
    rows = q.order_by(RiskAssessment.assessed_at.desc()).limit(min(500, limit)).all()
    return [risk_dict(r) for r in rows]


@router.post("/analyze/{patient_id}")
def analyze_one(patient_id: int, request: Request, user: User = Depends(require_roles("admin", "doctor", "researcher")),
                db: Session = Depends(get_db)):
    p = db.query(Patient).filter(Patient.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    res = analyze_patient(db, p, store=True, create_alert=True)
    if res is None:
        raise HTTPException(status_code=400, detail="Not enough observations (need at least 3) to analyse this patient")
    log_action(db, user, "risk_analysis_run", "patient", p.id, f"level={res['risk_level']} score={res['risk_score']}",
               request.client.host if request.client else None)
    return res


@router.post("/analyze-all")
def analyze_all(request: Request, user: User = Depends(require_roles("admin", "doctor", "researcher")),
                db: Session = Depends(get_db)):
    pats = db.query(Patient).filter(Patient.is_active == True).all()  # noqa: E712
    done, skipped = 0, 0
    for p in pats:
        res = analyze_patient(db, p, store=True, create_alert=True)
        if res:
            done += 1
        else:
            skipped += 1
    log_action(db, user, "risk_analysis_run_all", "patient", None, f"analyzed={done} skipped={skipped}",
               request.client.host if request.client else None)
    return {"analyzed": done, "skipped_no_data": skipped}


@router.get("/patient/{patient_id}")
def patient_history(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.query(Patient).filter(Patient.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    assert_patient_access(db, user, p)
    rows = db.query(RiskAssessment).filter(RiskAssessment.patient_id == p.id).order_by(RiskAssessment.assessed_at.desc()).limit(30).all()
    return {"patient_id": p.id, "code": p.code, "assessments": [risk_dict(r) for r in rows]}
