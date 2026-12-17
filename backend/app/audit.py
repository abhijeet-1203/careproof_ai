from typing import Optional
from sqlalchemy.orm import Session
from .models import AuditLog, User
from .security import utcnow


def log_action(db: Session, user: Optional[User], action: str, entity: str = None, entity_id=None,
               detail: str = "", ip: Optional[str] = None, commit: bool = True):
    row = AuditLog(
        at=utcnow(),
        user_email=user.email if user else "system",
        user_role=user.role if user else "system",
        action=action,
        entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        detail=detail[:2000] if detail else None,
        ip_address=ip,
    )
    db.add(row)
    if commit:
        db.commit()
    return row
