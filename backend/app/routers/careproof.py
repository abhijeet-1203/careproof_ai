from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Patient, CareProofAssessment, CareProofPillar, CareProofIndicator, User
from ..schemas import CareProofConfigUpdate
from ..deps import get_current_user, require_roles, visible_patients_query, assert_patient_access
from ..audit import log_action
from ..security import utcnow
from ..services.careproof_engine import get_standard, assess_patient
from .helpers import latest_assessment_map

router = APIRouter(prefix="/api/careproof", tags=["careproof"])


def _a_dict(a: CareProofAssessment, patient_code=None) -> dict:
    return {
        "id": a.id, "patient_id": a.patient_id, "patient_code": patient_code,
        "assessed_at": a.assessed_at.isoformat() + "Z", "period_start": str(a.period_start),
        "period_end": str(a.period_end), "total_score": a.total_score, "max_score": a.max_score,
        "pillar_scores": a.pillar_scores or [], "indicator_scores": a.indicator_scores or [],
        "evidence_completeness": a.evidence_completeness, "critical_failures": a.critical_failures or [],
        "gate_status": a.gate_status, "score_band": a.score_band, "recommendations": a.recommendations or [],
        "methodology_version": a.methodology_version, "data_source": a.data_source, "created_by": a.created_by,
    }


@router.get("/config")
def config(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_standard(db)


@router.put("/config")
def update_config(body: CareProofConfigUpdate, request: Request, user: User = Depends(require_roles("admin")),
                  db: Session = Depends(get_db)):
    if not body.pillars and not body.indicators:
        raise HTTPException(status_code=400, detail="Provide pillars and/or indicators to update")
    changed = []
    if body.pillars:
        for item in body.pillars:
            p = db.query(CareProofPillar).filter(CareProofPillar.code == item.get("code")).first()
            if not p:
                continue
            if "weight" in item and item["weight"] is not None:
                w = float(item["weight"])
                if w <= 0 or w > 100:
                    raise HTTPException(status_code=400, detail=f"Invalid pillar weight for {p.code}")
                p.weight = w; changed.append(f"pillar:{p.code}")
            if "name" in item and item["name"]:
                p.name = item["name"]
            if "description" in item and item["description"] is not None:
                p.description = item["description"]
    if body.indicators:
        for item in body.indicators:
            ind = db.query(CareProofIndicator).filter(CareProofIndicator.code == item.get("code")).first()
            if not ind:
                continue
            if "weight" in item and item["weight"] is not None:
                w = float(item["weight"])
                if w < 0 or w > 50:
                    raise HTTPException(status_code=400, detail=f"Invalid indicator weight for {ind.code}")
                ind.weight = w; changed.append(f"indicator:{ind.code}")
            if "required_performance" in item and item["required_performance"] is not None:
                r = float(item["required_performance"])
                if r <= 0:
                    raise HTTPException(status_code=400, detail=f"required_performance must be > 0 ({ind.code})")
                ind.required_performance = r
            if "critical" in item and item["critical"] is not None:
                ind.critical = bool(item["critical"])
            if "active" in item and item["active"] is not None:
                ind.active = bool(item["active"])
            if "description" in item and item["description"] is not None:
                ind.description = item["description"]
            changed.append(f"indicator:{ind.code}")
    db.commit()
    log_action(db, user, "standard_configured", "careproof_standard", None, ", ".join(changed[:40]),
               request.client.host if request.client else None)
    return get_standard(db)


@router.post("/assess/{patient_id}")
def assess_one(patient_id: int, request: Request, user: User = Depends(require_roles("admin", "doctor", "researcher")),
               db: Session = Depends(get_db)):
    p = db.query(Patient).filter(Patient.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    res = assess_patient(db, p, created_by=f"{user.name} ({user.email})")
    log_action(db, user, "careproof_assessed", "patient", p.id, f"score={res['total_score']} gate={res['gate_status']}",
               request.client.host if request.client else None)
    res["patient_code"] = p.code
    return res


@router.post("/assess-all")
def assess_all(request: Request, user: User = Depends(require_roles("admin", "doctor", "researcher")),
               db: Session = Depends(get_db)):
    pats = db.query(Patient).filter(Patient.is_active == True).all()  # noqa: E712
    n = 0
    for p in pats:
        assess_patient(db, p, created_by=f"{user.name} ({user.email})")
        n += 1
    log_action(db, user, "careproof_assess_all", "careproof", None, f"assessments={n}",
               request.client.host if request.client else None)
    return {"assessed": n}


@router.get("/assessments")
def list_assessments(patient_id: int = None, limit: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(CareProofAssessment)
    if patient_id:
        p = db.query(Patient).filter(Patient.id == patient_id).first()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        assert_patient_access(db, user, p)
        q = q.filter(CareProofAssessment.patient_id == patient_id)
    rows = q.order_by(CareProofAssessment.assessed_at.desc(), CareProofAssessment.id.desc()).limit(min(400, limit)).all()
    visible = {p.id: p for p in visible_patients_query(db, user).all()}
    out = []
    for a in rows:
        if user.role in ("nurse", "caregiver") and a.patient_id not in visible:
            continue
        out.append({"id": a.id, "patient_id": a.patient_id, "patient_code": visible[a.patient_id].code if a.patient_id in visible else None,
                    "assessed_at": a.assessed_at.isoformat() + "Z", "total_score": a.total_score,
                    "gate_status": a.gate_status, "score_band": a.score_band,
                    "evidence_completeness": a.evidence_completeness,
                    "critical_failures_count": len(a.critical_failures or [])})
    return out


@router.get("/assessments/{assessment_id}")
def get_assessment(assessment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = db.query(CareProofAssessment).filter(CareProofAssessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    p = db.query(Patient).filter(Patient.id == a.patient_id).first()
    if p:
        assert_patient_access(db, user, p)
    d = _a_dict(a, p.code if p else None)
    d["patient_name"] = ("De-identified participant" if user.role == "researcher" else p.name) if p else None
    return d


@router.get("/summary")
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pats = visible_patients_query(db, user).all()
    amap = latest_assessment_map(db, [p.id for p in pats])
    assessments = list(amap.values())
    dist = {"blocked": 0, "90-100": 0, "80-89": 0, "65-79": 0, "50-64": 0, "<50": 0}
    pillars = {}
    for a in assessments:
        if a.gate_status == "blocked":
            dist["blocked"] += 1
        elif a.total_score >= 90:
            dist["90-100"] += 1
        elif a.total_score >= 80:
            dist["80-89"] += 1
        elif a.total_score >= 65:
            dist["65-79"] += 1
        elif a.total_score >= 50:
            dist["50-64"] += 1
        else:
            dist["<50"] += 1
        for p in (a.pillar_scores or []):
            if p.get("included"):
                pillars.setdefault(p["code"], {"name": p["name"], "values": []})["values"].append((p["score"] / p["max"]) * 100)
    pillar_avg = [{"code": k, "name": v["name"], "mean_pct": round(sum(v["values"]) / len(v["values"]), 1)} for k, v in pillars.items()]
    avg = round(sum(a.total_score for a in assessments) / len(assessments), 1) if assessments else 0
    ev = round(sum(a.evidence_completeness for a in assessments) / len(assessments) * 100, 1) if assessments else 0
    return {"assessed_patients": len(assessments), "avg_score": avg, "avg_evidence_completeness": ev,
            "distribution": dist, "pillar_averages": pillar_avg}
