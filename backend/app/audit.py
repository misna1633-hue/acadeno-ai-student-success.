"""Append-only audit trail. Never log passwords, tokens or raw CSV contents."""
from typing import Optional

from sqlalchemy.orm import Session

from .access_rules import scrub
from .models import AuditLog, User

def log(db: Session, actor: Optional[User], action: str, target_type: str = "", target_id="", detail: dict = None,
        ip: str = "", commit: bool = True):
    db.add(AuditLog(actor_id=actor.id if actor else None, actor_name=(actor.full_name if actor else "system"),
                    actor_role=(actor.role if actor else ""), action=action, target_type=target_type,
                    target_id=str(target_id), detail=scrub(detail), ip=ip))
    if commit:
        db.commit()
