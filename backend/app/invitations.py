"""Invitation lifecycle: create -> (e-mail) -> verify -> activate. Tokens are stored hashed and are single use."""
from datetime import datetime
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .config import settings
from .emailer import invitation_body, queue_email
from .models import Invitation, User
from .tokens import expiry, hash_token, new_token, token_state

MAX_FAILED = 5


def create_invitation(db: Session, user: User, created_by: Optional[int] = None, wave: str = None, send: bool = True):
    """Revokes older pending invitations, creates a fresh one and queues the e-mail. Returns (invitation, plaintext_token)."""
    db.execute(update(Invitation).where(Invitation.user_id == user.id, Invitation.status == "pending").values(status="revoked"))
    token = new_token()
    inv = Invitation(user_id=user.id, token_hash=hash_token(token), wave=wave, created_by=created_by,
                     expires_at=expiry(settings.INVITE_TTL_HOURS))
    db.add(inv)
    db.flush()
    if send:
        link = f"{settings.APP_BASE_URL}/activate?token={token}"
        queue_email(db, user.email, "Activate your Acadeno account",
                    invitation_body(user.full_name, link, settings.INVITE_TTL_HOURS, user.role), invitation_id=inv.id)
        user.account_status = "invited"
    return inv, token


def find(db: Session, token: str) -> Optional[Invitation]:
    return db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(token)))


def state_of(inv: Invitation) -> str:
    return token_state(inv.status, inv.expires_at)


def display_status(user: User, inv: Optional[Invitation]) -> str:
    """pending | invited | active | expired | deactivated"""
    if user.account_status == "deactivated" or not user.is_active:
        return "deactivated"
    if user.account_status == "active":
        return "active"
    if inv is not None and state_of(inv) == "expired":
        return "expired"
    return user.account_status


def activate(db: Session, inv: Invitation, user: User, password_hash: str):
    inv.status, inv.used_at = "used", datetime.utcnow()
    user.password_hash = password_hash
    user.account_status = "active"
    user.must_change_password = False
    user.is_active = True
