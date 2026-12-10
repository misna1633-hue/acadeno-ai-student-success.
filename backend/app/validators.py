import re

from fastapi import HTTPException

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
COMMON = {"password", "password1", "12345678", "123456789", "qwerty123", "admin123", "student123", "letmein123", "iloveyou1"}


def clean_email(email: str) -> str:
    e = (email or "").strip().lower()
    if not EMAIL_RE.match(e) or len(e) > 160:
        raise HTTPException(422, "Please enter a valid e-mail address.")
    return e


def check_password(password: str, email: str = ""):
    if len(password) < 8:
        raise HTTPException(422, "Password must be at least 8 characters.")
    if password != password.strip():
        raise HTTPException(422, "Password must not start or end with a space.")
    if password.lower() == email.lower() or password.lower() in COMMON:
        raise HTTPException(422, "That password is too easy to guess. Choose a different one.")
