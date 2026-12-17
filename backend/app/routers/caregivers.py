from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Caregiver, CaregiverAssessment, CaregiverTraining, Patient, User
from ..schemas import CaregiverCreate, CaregiverUpdate, CaregiverAssessmentCreate
from ..deps import get_current_user, require_roles
from ..security import utcnow
from ..audit import log_action
from ..services.competency import caregiver_competency, CATEGORIES

router = APIRouter(prefix="/api/caregivers", tags=["caregivers"])
VALID_CATS = [c[0] for c in CATEGORIES]


def _date(v):
    if not v:
        return None
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(v)).date()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date (YYYY-MM-DD)")


@router.get("")
def list_caregivers(role: str = "", status: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Caregiver)
    if role:
        q = q.filter(Caregiver.role == role)
    if status:
        q = q.filter(Caregiver.status == status)
    out = []
    for c in q.order_by(Caregiver.code).all():
        comp = caregiver_competency(db, c)
        out.append({"id": c.id, "code": c.code, "name": c.name, "role": c.role, "status": c.status,
                    "experience_years": c.experience_years, "competency_score": comp["competency_score"],
                    "validated_practical_categories": comp["validated_practical_categories"],
                    "training_current_categories": comp["training_current_categories"],
                    "theory_avg": comp["theory_avg"], "practical_validated_avg": comp["practical_validated_avg"],
                    "gaps": len(comp["gaps"]),
                    "assigned_patients": db.query(Patient).filter(Patient.assigned_caregiver_id == c.id, Patient.is_active == True).count()})  # noqa: E712
    return out


@router.get("/summary")
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cgs = db.query(Caregiver).all()
    comps = [caregiver_competency(db, c) for c in cgs]
    scores = [c["competency_score"] for c in comps]
    return {"total": len(comps), "active": sum(1 for c in cgs if c.status == "active"),
            "mean_competency": round(sum(scores) / len(scores), 1) if scores else 0,
            "below_60": sum(1 for s in scores if s < 60),
            "fully_validated_practical": sum(1 for c in comps if c["validated_practical_categories"] == 9),
            "total_gaps": sum(len(c["gaps"]) for c in comps)}


@router.post("", status_code=201)
def create_caregiver(body: CaregiverCreate, request: Request, user: User = Depends(require_roles("admin")),
                     db: Session = Depends(get_db)):
    last = db.query(Caregiver).order_by(Caregiver.id.desc()).first()
    num = 1
    if last and last.code.startswith("CP-C"):
        try:
            num = int(last.code.split("-")[-1].lstrip("C")) + 1
        except ValueError:
            pass
    c = Caregiver(code=f"CP-C{num:03d}", name=body.name, role=body.role, qualifications=body.qualifications,
                  experience_years=body.experience_years, status=body.status, joined_date=utcnow().date())
    db.add(c); db.flush()
    log_action(db, user, "caregiver_added", "caregiver", c.id, c.code, request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(c)
    return {"id": c.id, "code": c.code, "name": c.name, "role": c.role}


@router.get("/{caregiver_id}")
def get_caregiver(caregiver_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.query(Caregiver).filter(Caregiver.id == caregiver_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Caregiver not found")
    comp = caregiver_competency(db, c)
    comp["assigned_patients"] = [{"id": p.id, "code": p.code, "name": ("De-identified participant" if user.role == "researcher" else p.name),
                                  "monitoring_status": p.monitoring_status}
                                 for p in db.query(Patient).filter(Patient.assigned_caregiver_id == c.id, Patient.is_active == True).all()]  # noqa: E712
    comp["trainings"] = [{"id": t.id, "title": t.title, "category": t.category, "completed_at": str(t.completed_at),
                          "expires_at": str(t.expires_at) if t.expires_at else None}
                         for t in db.query(CaregiverTraining).filter(CaregiverTraining.caregiver_id == c.id).all()]
    return comp


@router.patch("/{caregiver_id}")
def update_caregiver(caregiver_id: int, body: CaregiverUpdate, request: Request, user: User = Depends(require_roles("admin", "doctor")),
                     db: Session = Depends(get_db)):
    c = db.query(Caregiver).filter(Caregiver.id == caregiver_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Caregiver not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    log_action(db, user, "caregiver_updated", "caregiver", c.id, c.code, request.client.host if request.client else None, commit=False)
    db.commit()
    return {"ok": True}


@router.post("/{caregiver_id}/assessments", status_code=201)
def add_assessment(caregiver_id: int, body: CaregiverAssessmentCreate, request: Request,
                   user: User = Depends(require_roles("admin", "doctor")), db: Session = Depends(get_db)):
    c = db.query(Caregiver).filter(Caregiver.id == caregiver_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Caregiver not found")
    if body.category not in VALID_CATS:
        raise HTTPException(status_code=400, detail=f"category must be one of {', '.join(VALID_CATS)}")
    if body.method not in ("theory_quiz", "practical_assessment"):
        raise HTTPException(status_code=400, detail="method must be theory_quiz or practical_assessment")
    is_validated = bool(body.is_validated and body.method == "practical_assessment" and body.assessor_qualification)
    if body.method == "practical_assessment" and body.is_validated and not body.assessor_qualification:
        raise HTTPException(status_code=400, detail="A validated practical assessment requires the assessor's qualification")
    a = CaregiverAssessment(caregiver_id=c.id, category=body.category, method=body.method, score=body.score,
                            assessor_name=body.assessor_name, assessor_qualification=body.assessor_qualification,
                            is_validated=is_validated, assessed_at=utcnow(), expires_at=_date(body.expires_at))
    db.add(a); db.flush()
    log_action(db, user, "caregiver_assessment_recorded", "caregiver", c.id,
               f"{body.category}/{body.method} score={body.score} validated={is_validated}",
               request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(a)
    return {"id": a.id, "category": a.category, "method": a.method, "score": a.score, "is_validated": a.is_validated,
            "assessor_qualification": a.assessor_qualification, "assessed_at": a.assessed_at.isoformat() + "Z"}


@router.get("/{caregiver_id}/report")
def caregiver_report(caregiver_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_caregiver(caregiver_id, user, db)
