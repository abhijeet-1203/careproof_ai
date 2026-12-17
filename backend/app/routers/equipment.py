from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Equipment, EquipmentService, Patient, User
from ..schemas import EquipmentCreate, EquipmentUpdate, EquipmentServiceCreate
from ..deps import get_current_user, require_roles
from ..security import utcnow
from ..audit import log_action

router = APIRouter(prefix="/api/equipment", tags=["equipment"])

SERVICE_TYPES = ["calibration", "preventive_maintenance", "inspection", "fault_report", "replacement", "retirement"]


def _date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value)).date()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date (use YYYY-MM-DD)")


def eq_dict(e: Equipment, patient_code=None) -> dict:
    return {"id": e.id, "code": e.code, "name": e.name, "category": e.category, "manufacturer": e.manufacturer,
            "model": e.model, "serial_number": e.serial_number, "patient_id": e.patient_id,
            "patient_code": patient_code,
            "purchase_date": str(e.purchase_date) if e.purchase_date else None,
            "install_date": str(e.install_date) if e.install_date else None,
            "last_inspection": str(e.last_inspection) if e.last_inspection else None,
            "calibration_date": str(e.calibration_date) if e.calibration_date else None,
            "calibration_due": str(e.calibration_due) if e.calibration_due else None,
            "next_maintenance": str(e.next_maintenance) if e.next_maintenance else None,
            "warranty_end": str(e.warranty_end) if e.warranty_end else None,
            "condition": e.condition, "status": e.status, "last_functional_check": str(e.last_functional_check) if e.last_functional_check else None,
            "notes": e.notes}


def _codes(db: Session):
    return {p.id: p.code for p in db.query(Patient.id, Patient.code).all()}


@router.get("")
def list_equipment(status: str = "", category: str = "", search: str = "", user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    q = db.query(Equipment)
    if status:
        q = q.filter(Equipment.status == status)
    if category:
        q = q.filter(Equipment.category == category)
    rows = q.order_by(Equipment.code).all()
    codes = _codes(db)
    out = [eq_dict(e, codes.get(e.patient_id)) for e in rows]
    if search:
        s = search.lower()
        out = [e for e in out if s in (e["code"] + " " + e["name"] + " " + (e["manufacturer"] or "") + " " + (e["serial_number"] or "") + " " + (e["patient_code"] or "")).lower()]
    return out


@router.get("/summary")
def equipment_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.query(Equipment).all()
    counts = {}
    for e in items:
        counts[e.status] = counts.get(e.status, 0) + 1
    today = utcnow().date()
    soon = [e for e in items if e.status in ("maintenance_due", "calibration_expired", "under_repair")]
    due_30 = [e for e in items if e.status == "operational" and e.calibration_due and 0 <= (e.calibration_due - today).days <= 30]
    total = len(items) or 1
    return {"total": len(items), "by_status": counts,
            "operational_pct": round(counts.get("operational", 0) / total * 100, 1),
            "needs_attention": len(soon), "calibration_due_within_30d": len(due_30),
            "categories": sorted(set(e.category for e in items))}


@router.post("", status_code=201)
def create_equipment(body: EquipmentCreate, request: Request, user: User = Depends(require_roles("admin", "doctor")),
                     db: Session = Depends(get_db)):
    if body.category not in {"pulse_oximeter", "bp_monitor", "thermometer", "oxygen_concentrator", "glucose_monitor",
                             "ecg_device", "nebulaser", "nebuliser", "patient_monitor"}:
        if not body.category:
            raise HTTPException(status_code=400, detail="category is required")
    last = db.query(Equipment).order_by(Equipment.id.desc()).first()
    num = 1
    if last and last.code.startswith("CP-E"):
        try:
            num = int(last.code.split("-")[-1].lstrip("E")) + 1
        except ValueError:
            pass
    e = Equipment(code=f"CP-E{num:03d}", name=body.name, category=body.category, manufacturer=body.manufacturer,
                  model=body.model, serial_number=body.serial_number, patient_id=body.patient_id,
                  purchase_date=_date(body.purchase_date), install_date=_date(body.install_date),
                  calibration_due=_date(body.calibration_due), next_maintenance=_date(body.next_maintenance),
                  warranty_end=_date(body.warranty_end), condition=body.condition, status=body.status,
                  notes=body.notes)
    db.add(e); db.flush()
    log_action(db, user, "equipment_registered", "equipment", e.id, e.code,
               request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(e)
    return eq_dict(e, _codes(db).get(e.patient_id))


@router.get("/{equipment_id}")
def get_equipment(equipment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Equipment not found")
    d = eq_dict(e, _codes(db).get(e.patient_id))
    svc = db.query(EquipmentService).filter(EquipmentService.equipment_id == e.id).order_by(EquipmentService.performed_at.desc()).all()
    d["services"] = [{"id": s.id, "service_type": s.service_type, "performed_at": s.performed_at.isoformat() + "Z",
                      "performed_by": s.performed_by, "outcome": s.outcome, "notes": s.notes, "verified": s.verified} for s in svc]
    return d


@router.patch("/{equipment_id}")
def update_equipment(equipment_id: int, body: EquipmentUpdate, request: Request,
                     user: User = Depends(require_roles("admin", "doctor")), db: Session = Depends(get_db)):
    e = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Equipment not found")
    data = body.model_dump(exclude_unset=True)
    for k in ("calibration_due", "next_maintenance"):
        if k in data:
            data[k] = _date(data[k])
    if "status" in data and data["status"] not in ("operational", "maintenance_due", "calibration_expired", "under_repair", "retired"):
        raise HTTPException(status_code=400, detail="Invalid equipment status")
    if "patient_id" in data and data["patient_id"] is not None:
        if not db.query(Patient).filter(Patient.id == data["patient_id"]).first():
            raise HTTPException(status_code=404, detail="Patient not found for assignment")
    for k, v in data.items():
        setattr(e, k, v)
    log_action(db, user, "equipment_updated", "equipment", e.id, e.code,
               request.client.host if request.client else None, commit=False)
    db.commit()
    return eq_dict(e, _codes(db).get(e.patient_id))


@router.delete("/{equipment_id}")
def retire_equipment(equipment_id: int, request: Request, user: User = Depends(require_roles("admin")),
                     db: Session = Depends(get_db)):
    e = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Equipment not found")
    e.status = "retired"
    e.patient_id = None
    db.add(EquipmentService(equipment_id=e.id, service_type="retirement", performed_at=utcnow(),
                            performed_by=user.name, outcome="passed", notes="Retired via equipment register", verified=True))
    log_action(db, user, "equipment_retired", "equipment", e.id, e.code,
               request.client.host if request.client else None, commit=False)
    db.commit()
    return {"ok": True, "status": "retired"}


@router.post("/{equipment_id}/service", status_code=201)
def add_service(equipment_id: int, body: EquipmentServiceCreate, request: Request,
                user: User = Depends(require_roles("admin", "doctor")), db: Session = Depends(get_db)):
    e = db.query(Equipment).filter(Equipment.id == equipment_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Equipment not found")
    if body.service_type not in SERVICE_TYPES:
        raise HTTPException(status_code=400, detail=f"service_type must be one of {', '.join(SERVICE_TYPES)}")
    if body.outcome not in ("passed", "failed", "resolved", "open"):
        raise HTTPException(status_code=400, detail="outcome must be passed, failed, resolved or open")
    now = utcnow(); today = now.date()
    svc = EquipmentService(equipment_id=e.id, service_type=body.service_type, performed_at=now,
                           performed_by=body.performed_by or user.name, outcome=body.outcome,
                           notes=body.notes, verified=True)
    db.add(svc)
    if body.service_type == "calibration" and body.outcome == "passed":
        e.calibration_date = today; e.calibration_due = today + timedelta(days=365)
        if e.status == "calibration_expired":
            e.status = "operational"
    elif body.service_type == "preventive_maintenance" and body.outcome == "passed":
        e.next_maintenance = today + timedelta(days=180)
        if e.status == "maintenance_due":
            e.status = "operational"
    elif body.service_type == "inspection":
        e.last_inspection = today
        e.last_functional_check = today
        e.status = "under_repair" if body.outcome == "failed" else ("operational" if e.status == "under_repair" else e.status)
    elif body.service_type == "fault_report":
        e.status = "under_repair" if body.outcome == "open" else ("operational" if e.status == "under_repair" else e.status)
    elif body.service_type == "replacement" and body.outcome == "passed":
        e.status = "operational"
    elif body.service_type == "retirement":
        e.status = "retired"; e.patient_id = None
    log_action(db, user, "equipment_service_recorded", "equipment", e.id,
               f"{body.service_type}/{body.outcome}", request.client.host if request.client else None, commit=False)
    db.commit(); db.refresh(svc)
    return {"id": svc.id, "equipment": eq_dict(e, _codes(db).get(e.patient_id))}
