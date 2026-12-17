"""Authentication and server-side role-based access control."""
from typing import Optional
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from .database import get_db
from .models import User, Patient, Caregiver
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)

# Capability matrix (documented in README):
# admin      - full access incl. user management, standards configuration, settings, reset.
# doctor     - clinical supervisor: read all clinical data, edit care plans, run analyses,
#              acknowledge/resolve/escalate alerts, manage incidents, approve outcomes.
# nurse      - assigned patients only: add observations & care documentation, acknowledge alerts,
#              report incidents, view care plans.
# caregiver  - patients assigned via linked Caregiver record: view assigned patients, add care
#              documentation, report incidents.
# researcher - read-only de-identified analytics, CareProof assessments, research workspace, exports.


def get_current_user(request: Request, creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer), db: Session = Depends(get_db)) -> User:
    token = creds.credentials if (creds is not None and creds.credentials) else request.cookies.get("cp_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not active")
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail=f"Role '{user.role}' is not permitted to perform this action")
        return user
    return dependency


def caregiver_for_user(db: Session, user: User) -> Optional[Caregiver]:
    return db.query(Caregiver).filter(Caregiver.user_id == user.id).first()


def can_access_patient(db: Session, user: User, patient: Patient) -> bool:
    if user.role in ("admin", "doctor", "researcher"):
        return True
    if user.role == "nurse":
        return patient.assigned_nurse_id == user.id
    if user.role == "caregiver":
        cg = caregiver_for_user(db, user)
        return cg is not None and patient.assigned_caregiver_id == cg.id
    return False


def assert_patient_access(db: Session, user: User, patient: Patient):
    if not can_access_patient(db, user, patient):
        raise HTTPException(status_code=403, detail="You do not have access to this patient (not assigned)")


def visible_patients_query(db: Session, user: User):
    q = db.query(Patient)
    if user.role == "nurse":
        q = q.filter(Patient.assigned_nurse_id == user.id)
    elif user.role == "caregiver":
        cg = caregiver_for_user(db, user)
        q = q.filter(Patient.assigned_caregiver_id == (cg.id if cg else -1))
    return q
