from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..schemas import LoginRequest
from ..security import verify_password, hash_password, create_access_token
from ..config import JWT_TTL_HOURS
from ..deps import get_current_user
from ..audit import log_action

router = APIRouter(prefix="/api/auth", tags=["auth"])

CAPABILITIES = {
    "admin": ["manage_users", "manage_patients", "manage_equipment", "view_analytics", "configure_standard",
              "generate_reports", "manage_settings", "reset_data", "manage_devices", "clinical_actions"],
    "doctor": ["manage_patients", "view_analytics", "clinical_actions", "acknowledge_alerts", "manage_incidents",
               "run_analysis", "generate_reports", "manage_devices"],
    "nurse": ["view_assigned_patients", "add_observations", "add_care_documentation", "acknowledge_alerts",
              "report_incidents", "generate_reports"],
    "caregiver": ["view_assigned_patients", "add_care_documentation", "report_incidents", "generate_reports"],
    "researcher": ["view_deidentified_analytics", "view_careproof", "manage_research", "generate_reports", "run_analysis"],
}


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "is_active": u.is_active,
            "capabilities": CAPABILITIES.get(u.role, [])}


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.strip().lower()).first()
    ip = request.client.host if request.client else None
    if not user or not verify_password(body.password, user.password_hash):
        log_action(db, None, "login_failed", "user", None, f"email={body.email}", ip)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is inactive")
    token = create_access_token({"sub": str(user.id), "role": user.role, "email": user.email})
    # Cookie session in addition to the bearer token: some preview proxies strip Authorization headers.
    response.set_cookie("cp_token", token, max_age=JWT_TTL_HOURS * 3600, httponly=True, samesite="lax", path="/")
    log_action(db, user, "login", "user", user.id, f"role={user.role}", ip)
    return {"token": token, "token_type": "bearer", "user": user_out(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"user": user_out(user)}


@router.post("/logout")
def logout(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    response.delete_cookie("cp_token", path="/")
    log_action(db, user, "logout", "user", user.id, "", request.client.host if request.client else None)
    return {"ok": True}


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


@router.post("/change-password")
def change_password(body: PasswordChange, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if len(body.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    log_action(db, user, "password_changed", "user", user.id, "", request.client.host if request.client else None)
    return {"ok": True}
