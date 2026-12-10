import hmac
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, invitations
from ..config import settings
from ..db import get_db
from ..models import Student, User, UserActivity
from ..ratelimit import activation_limiter, lockout, login_limiter
from ..security import create_token, current_user, hash_password, verify_password
from ..validators import check_password, clean_email

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str
    portal: Optional[str] = None  # "student" | "admin": which tab the person used


class SetupIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=160)
    password: str = Field(min_length=8, max_length=128)
    setup_code: str = Field("", max_length=200)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


def _user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.full_name, "role": u.role, "student_id": u.student_id,
            "must_change_password": bool(u.must_change_password), "can_import": u.role == "admin",
            "can_add_students": bool(u.can_add_students) or u.role == "admin"}


def _has_admin(db: Session) -> bool:
    return db.scalar(select(User.id).where(User.role == "admin").limit(1)) is not None


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip, email = _ip(request), body.email.strip().lower()
    if not login_limiter.allow(ip):
        raise HTTPException(429, "Too many attempts. Please wait a minute and try again.")
    left = lockout.is_locked(email)
    if left:
        raise HTTPException(429, f"Too many failed sign-ins. Try again in {left // 60 + 1} minute(s).")
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(body.password, user.password_hash):
        lockout.failure(email)
        audit.log(db, user, "login_failed", "user", user.id if user else "", {"email": email}, ip)
        raise HTTPException(401, "Incorrect e-mail or password")
    if not user.is_active or user.account_status == "deactivated":
        raise HTTPException(403, "This account has been deactivated. Please contact your program office.")
    if user.account_status in ("pending", "invited"):
        raise HTTPException(403, "This account is not activated yet. Use the link in your invitation e-mail.")
    staff = user.role in ("admin", "mentor")
    if body.portal == "student" and staff:
        raise HTTPException(403, "This is a staff account. Use the Staff tab to sign in.")
    if body.portal in ("admin", "staff") and not staff:
        raise HTTPException(403, "This is a student account. Use the Student tab to sign in.")
    lockout.success(email)
    user.last_login_at = datetime.utcnow()
    if user.role == "student":  # count distinct active days
        try:
            today = date.today()
            if not db.scalar(select(UserActivity.id).where(UserActivity.user_id == user.id, UserActivity.day == today)):
                db.add(UserActivity(user_id=user.id, day=today))
        except Exception:
            db.rollback()
    db.commit()
    audit.log(db, user, "login", "user", user.id, None, ip)
    return {"token": create_token(user), "user": _user_out(user)}


class ActivateIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    student_id: str = Field("", max_length=16)  # students confirm their ID as a second factor
    accept_privacy: bool = False                # the person confirms they have read the privacy notice


def _inv_user(db: Session, token: str):
    inv = invitations.find(db, token)
    if inv is None:
        raise HTTPException(404, "This activation link is not valid.")
    user = db.get(User, inv.user_id)
    state = invitations.state_of(inv)
    if state != "pending":
        msg = {"used": "This link has already been used. Sign in instead.",
               "expired": "This link has expired. Ask your program office to resend it.",
               "revoked": "This link was replaced by a newer one or withdrawn."}[state]
        raise HTTPException(410, msg)
    return inv, user


@router.get("/invitation/{token}")
def verify_invitation(token: str, request: Request, db: Session = Depends(get_db)):
    if not activation_limiter.allow(_ip(request)):
        raise HTTPException(429, "Too many attempts. Please wait and try again.")
    inv, user = _inv_user(db, token)
    return {"name": user.full_name, "role": user.role, "email": user.email,
            "needs_student_id": user.role == "student", "expires_at": inv.expires_at.isoformat()}


@router.post("/activate")
def activate_account(body: ActivateIn, request: Request, db: Session = Depends(get_db)):
    ip = _ip(request)
    if not activation_limiter.allow(ip):
        raise HTTPException(429, "Too many attempts. Please wait and try again.")
    inv, user = _inv_user(db, body.token)
    if user.role == "student" and body.student_id.strip().upper() != (user.student_id or "").upper():
        inv.failed_attempts += 1
        if inv.failed_attempts >= invitations.MAX_FAILED:
            inv.status = "revoked"
        db.commit()
        audit.log(db, user, "activation_failed", "user", user.id, {"reason": "student id mismatch"}, ip)
        raise HTTPException(403, "The student ID does not match this invitation.")
    if not body.accept_privacy:
        raise HTTPException(422, "Please read and accept the privacy notice to activate your account.")
    check_password(body.password, user.email)
    invitations.activate(db, inv, user, hash_password(body.password))
    user.privacy_accepted_at, user.privacy_version = datetime.utcnow(), settings.PRIVACY_VERSION
    user.last_login_at = datetime.utcnow()
    db.commit()
    audit.log(db, user, "account_activated", "user", user.id, None, ip)
    return {"token": create_token(user), "user": _user_out(user)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _user_out(user)


@router.get("/setup-status")
def setup_status(db: Session = Depends(get_db)):
    """True only on a brand-new installation that has no admin yet."""
    needs = not _has_admin(db)
    return {"needs_setup": needs, "requires_code": bool(settings.SETUP_CODE) and needs}


@router.post("/setup")
def first_time_setup(body: SetupIn, db: Session = Depends(get_db)):
    """Creates the very first admin. Locks itself as soon as any admin exists."""
    if _has_admin(db):
        raise HTTPException(403, "Setup has already been completed. Sign in instead.")
    if settings.SETUP_CODE and not hmac.compare_digest(body.setup_code.encode(), settings.SETUP_CODE.encode()):
        raise HTTPException(403, "The setup code is incorrect.")
    email = clean_email(body.email)
    check_password(body.password, email)
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "A user with this e-mail already exists.")
    user = User(email=email, password_hash=hash_password(body.password), full_name=body.name.strip(), role="admin")
    db.add(user)
    db.commit()
    return {"token": create_token(user), "user": _user_out(user)}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "Your current password is incorrect.")
    if body.new_password == body.current_password:
        raise HTTPException(422, "Choose a new password that differs from the current one.")
    check_password(body.new_password, user.email)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    db.commit()
    return {"message": "Password changed.", "user": _user_out(user)}


@router.get("/public-config")
def public_config():
    """What the login, activation and privacy pages need to show: the institute, who to contact, and which AI services are in use."""
    from ..ai.llm import feature_llm
    names = {"gemini": "Google Gemini", "anthropic": "Anthropic Claude"}
    external = sorted({names[c.provider] for c in feature_llm.values() if c.provider in names})
    local = any(c.provider == "ollama" for c in feature_llm.values())
    return {"institute": settings.INSTITUTE_NAME, "privacy_contact": settings.PRIVACY_CONTACT, "privacy_version": settings.PRIVACY_VERSION,
            "ai_external": external, "ai_local": local, "ai_used": bool(external or local)}


@router.get("/demo")
def demo_accounts():
    """This install has no demo accounts."""
    return {"enabled": False}