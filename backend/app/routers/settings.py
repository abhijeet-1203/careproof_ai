from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, SystemSetting, AuditLog, Patient, CareProofAssessment, RiskAssessment
from ..schemas import UserCreate, UserUpdate, SettingsUpdate
from ..security import hash_password, utcnow
from ..deps import get_current_user, require_roles
from ..audit import log_action
from ..services.early_warning import get_config, DEFAULT_EARLY_WARNING
from ..config import DATASET_NOTICE, METHODOLOGY_VERSION, MODEL_VERSION

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/users")
def list_users(user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    return [{"id": u.id, "email": u.email, "name": u.name, "role": u.role, "is_active": u.is_active,
             "created_at": u.created_at.isoformat() if u.created_at else None}
            for u in db.query(User).order_by(User.id).all()]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, request: Request, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    u = User(email=email, name=body.name, role=body.role, password_hash=hash_password(body.password), is_active=True)
    db.add(u); db.commit(); db.refresh(u)
    log_action(db, user, "user_created", "user", u.id, f"{u.email} role={u.role}", request.client.host if request.client else None)
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "is_active": u.is_active}


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, request: Request, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if body.name is not None:
        u.name = body.name
    if body.role is not None:
        if body.role not in ["admin", "doctor", "nurse", "caregiver", "researcher"]:
            raise HTTPException(status_code=400, detail="Invalid role")
        u.role = body.role
    if body.is_active is not None:
        if u.id == user.id and not body.is_active:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
        u.is_active = body.is_active
    if body.password:
        if len(body.password) < 8:
            raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
        u.password_hash = hash_password(body.password)
    db.commit()
    log_action(db, user, "user_updated", "user", u.id, f"{u.email}", request.client.host if request.client else None)
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "is_active": u.is_active}


@router.get("/audit-logs")
def audit_logs(limit: int = 100, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    rows = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(min(500, max(1, limit))).all()
    return [{"id": r.id, "at": r.at.isoformat() + "Z", "user_email": r.user_email, "user_role": r.user_role,
             "action": r.action, "entity": r.entity, "entity_id": r.entity_id, "detail": r.detail,
             "ip_address": r.ip_address} for r in rows]


@router.get("/settings")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ew = get_config(db)
    dataset = db.query(SystemSetting).filter(SystemSetting.key == "dataset_info").first()
    seeds = db.query(SystemSetting).filter(SystemSetting.key == "seed_stats").first()
    key_row = db.query(SystemSetting).filter(SystemSetting.key == "device_ingest_key").first()
    key = (key_row.value or {}).get("key") if key_row else None
    return {
        "early_warning": ew,
        "early_warning_note": "Thresholds are configurable operational values, not clinically validated. Review with qualified clinicians before use.",
        "dataset_info": dataset.value if dataset else {"notice": DATASET_NOTICE},
        "seed_stats": seeds.value if seeds else None,
        "device_ingest_key": key if user.role in ("admin", "doctor") else "••••••••",
        "methodology_version": METHODOLOGY_VERSION, "model_version": MODEL_VERSION,
        "notice": DATASET_NOTICE,
    }


@router.put("/settings")
def update_settings(body: SettingsUpdate, request: Request, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    if body.early_warning is not None:
        cfg = body.early_warning
        if not isinstance(cfg, dict) or "thresholds" not in cfg:
            raise HTTPException(status_code=400, detail="early_warning must contain a thresholds object")
        merged = {**DEFAULT_EARLY_WARNING, **cfg}
        merged["thresholds"] = {**DEFAULT_EARLY_WARNING["thresholds"], **(cfg.get("thresholds") or {})}
        row = db.query(SystemSetting).filter(SystemSetting.key == "early_warning").first()
        if row:
            row.value = merged; row.updated_at = utcnow(); row.updated_by = user.email
        else:
            db.add(SystemSetting(key="early_warning", value=merged, updated_by=user.email))
        db.commit()
        log_action(db, user, "settings_updated", "early_warning", None, "Early-warning thresholds updated", request.client.host if request.client else None)
    return {"ok": True, "early_warning": get_config(db)}


@router.post("/admin/reset-data")
async def reset_demo(request: Request, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    import asyncio
    from ..devices.simulator import simulator
    from ..bootstrap import reset_demo as do_reset
    await simulator.stop()
    await asyncio.to_thread(do_reset)
    log_action(db, user, "reset_data", "dataset", None, "Monitoring dataset regenerated and models retrained",
               request.client.host if request.client else None)
    return {"ok": True, "message": "Monitoring dataset regenerated, models retrained and baseline assessments recomputed."}
