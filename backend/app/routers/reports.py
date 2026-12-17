from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pathlib import Path
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import ReportRecord, Patient, User
from ..schemas import ReportCreate
from ..deps import get_current_user, can_access_patient
from ..audit import log_action
from ..services.reporting import REPORT_TYPES, METHODOLOGY, generate_report

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/types")
def report_types(user: User = Depends(get_current_user)):
    patient_required = {"patient_monitoring", "patient_risk_history", "careproof_assessment"}
    return [{"type": k, "label": v, "methodology": METHODOLOGY[k], "requires_patient": k in patient_required}
            for k, v in REPORT_TYPES.items()]


@router.post("/generate")
def create_report(body: ReportCreate, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.report_type not in REPORT_TYPES:
        raise HTTPException(status_code=400, detail="Unknown report type")
    if body.patient_id is not None:
        p = db.query(Patient).filter(Patient.id == body.patient_id).first()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        if not can_access_patient(db, user, p):
            raise HTTPException(status_code=403, detail="Patient is not accessible to you")
    if body.report_type in {"patient_monitoring", "patient_risk_history", "careproof_assessment"} and body.patient_id is None:
        raise HTTPException(status_code=400, detail="patient_id is required for this report type")
    if user.role in ("nurse", "caregiver") and body.report_type in {"research_pilot_analysis", "monthly_quality"}:
        raise HTTPException(status_code=403, detail="This role cannot generate organisation-wide reports")
    try:
        rec = generate_report(db, user, body.report_type, body.format, body.patient_id, body.params or {})
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    log_action(db, user, "report_generated", "report", rec.id, f"{rec.report_id} {rec.report_type}.{rec.format}",
               request.client.host if request.client else None)
    return {"id": rec.id, "report_id": rec.report_id, "title": rec.title, "report_type": rec.report_type,
            "format": rec.format, "generated_at": rec.generated_at.isoformat() + "Z", "dataset_type": rec.dataset_type,
            "size_bytes": rec.size_bytes, "download_url": f"/api/reports/{rec.id}/download"}


@router.get("")
def list_reports(limit: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(ReportRecord).order_by(ReportRecord.id.desc()).limit(min(300, limit)).all()
    return [{"id": r.id, "report_id": r.report_id, "title": r.title, "report_type": r.report_type,
             "format": r.format, "generated_at": r.generated_at.isoformat() + "Z", "generated_by": r.generated_by,
             "dataset_type": r.dataset_type, "size_bytes": r.size_bytes, "patient_id": r.patient_id,
             "download_url": f"/api/reports/{r.id}/download"} for r in rows]


@router.get("/{report_id}/download")
def download_report(report_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.query(ReportRecord).filter(ReportRecord.id == report_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found")
    path = Path(r.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report file no longer exists - regenerate it")
    media = "application/pdf" if r.format == "pdf" else "text/csv"
    return FileResponse(str(path), media_type=media, filename=f"{r.report_id}.{r.format}")
