"""Invitation tokens: random, URL-safe, stored only as SHA-256 hashes, single use, short expiry."""
import hashlib
import secrets
from datetime import datetime, timedelta

DEFAULT_TTL_HOURS = 72


def new_token() -> str:
    return secrets.token_urlsafe(32)  # 256 bits of entropy


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def expiry(hours: int = DEFAULT_TTL_HOURS, now: datetime = None) -> datetime:
    return (now or datetime.utcnow()) + timedelta(hours=hours)


def token_state(status: str, expires_at: datetime, now: datetime = None) -> str:
    """pending | used | revoked | expired"""
    if status != "pending":
        return status
    return "expired" if (now or datetime.utcnow()) >= expires_at else "pending"
