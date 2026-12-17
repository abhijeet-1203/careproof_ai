"""Small serializers that keep API shapes stable and de-identify for researchers."""
from sqlalchemy.orm import Session
from .models import Patient, Caregiver, User


def patient_dict(p: Patient, user: User = None, db: Session = None) -> dict:
    name = p.name
    deidentified = False
    if user is not None and user.role == "researcher":
        name = f"De-identified participant {p.code}"
        deidentified = True
    out = {
        "id": p.id, "code": p.code, "name": name, "deidentified": deidentified,
        "age": p.age, "gender": p.gender, "medical_history": p.medical_history,
        "conditions": p.conditions or [], "assigned_nurse_id": p.assigned_nurse_id,
        "assigned_caregiver_id": p.assigned_caregiver_id, "start_date": str(p.start_date) if p.start_date else None,
        "care_plan": p.care_plan, "required_equipment": p.required_equipment or [],
        "monitoring_frequency": p.monitoring_frequency, "readings_per_day": p.readings_per_day,
        "baseline_vitals": p.baseline_vitals or {}, "monitoring_status": p.monitoring_status,
        "is_active": p.is_active, "created_at": p.created_at.isoformat() if p.created_at else None,
    }
    if db is not None:
        nurse = db.query(User).filter(User.id == p.assigned_nurse_id).first() if p.assigned_nurse_id else None
        cg = db.query(Caregiver).filter(Caregiver.id == p.assigned_caregiver_id).first() if p.assigned_caregiver_id else None
        out["assigned_nurse_name"] = nurse.name if nurse else None
        out["assigned_caregiver_name"] = cg.name if cg else None
        out["assigned_caregiver_code"] = cg.code if cg else None
    return out
