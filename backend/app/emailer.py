"""E-mail outbox with retry. Mails are queued in the DB and delivered in the background.

Backends: `console` (development - logs the message) and `smtp`. Mails never contain passwords, only activation links.
Once a mail is sent outside DEMO_MODE its body is blanked, because it contains a live activation link.
"""
import logging
import smtplib
from datetime import datetime
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import EmailOutbox

log = logging.getLogger("emailer")


RESERVED_TLDS = {"demo", "test", "example", "invalid", "localhost", "local"}
RESERVED_DOMAINS = {"example.com", "example.org", "example.net"}


class Undeliverable(Exception):
    """The address can never receive mail (demo or reserved domain); nothing is sent, so no bounce comes back to the sender."""


def is_undeliverable(addr: str) -> bool:
    domain = (addr or "").rsplit("@", 1)[-1].strip().lower()
    return not domain or domain in RESERVED_DOMAINS or domain.rsplit(".", 1)[-1] in RESERVED_TLDS


def queue_email(db: Session, to: str, subject: str, body: str, kind: str = "invitation", invitation_id: int = None) -> EmailOutbox:
    row = EmailOutbox(to_email=to, subject=subject, body=body, kind=kind, invitation_id=invitation_id)
    db.add(row)
    db.flush()
    return row


def _connect():
    """Port 465 = implicit TLS; otherwise plain connect and upgrade with STARTTLS when the server offers it (587)."""
    if settings.SMTP_PORT == 465:
        return smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15)
    s = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15)
    s.ehlo()
    if s.has_extn("starttls"):
        s.starttls()
        s.ehlo()
    return s


def mail_status() -> dict:
    """Whether activation mails really leave the server. `console` only prints them in the backend terminal."""
    real = settings.EMAIL_BACKEND == "smtp" and bool(settings.SMTP_HOST)
    return {"backend": settings.EMAIL_BACKEND, "real": real, "from": settings.SMTP_FROM if real else None,
            "problem": None if real else ("EMAIL_BACKEND is not 'smtp'" if settings.EMAIL_BACKEND != "smtp" else "SMTP_HOST is empty")}


def send_test(to: str) -> None:
    """Send one real message now (not queued) so a wrong password or blocked port shows up immediately. Raises on failure."""
    row = EmailOutbox(to_email=to, subject="Acadeno AI test e-mail", body="This is a test message. Activation e-mails will reach inboxes from this server.\n")
    if not mail_status()["real"]:
        raise RuntimeError("E-mail is not set up: set EMAIL_BACKEND=smtp and the SMTP_* values, then restart the backend.")
    _send(row)


def _send(row: EmailOutbox):
    if settings.EMAIL_BACKEND == "smtp":
        if is_undeliverable(row.to_email):
            raise Undeliverable(f"Not sent: {row.to_email} is a demo/example address that cannot receive mail.")
        if not settings.SMTP_HOST:
            raise RuntimeError("SMTP_HOST is not configured")
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = settings.SMTP_FROM, row.to_email, row.subject
        msg.set_content(row.body)
        with _connect() as s:
            if settings.SMTP_USER:
                s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            s.send_message(msg)
    else:
        log.info("[console mail] to=%s subject=%s\n%s", row.to_email, row.subject, row.body)


def deliver_pending(db: Session, limit: int = 100) -> dict:
    """Send queued mails; failures are kept (status 'failed') until EMAIL_MAX_ATTEMPTS, then left for a manual resend."""
    sent = failed = 0
    rows = db.scalars(select(EmailOutbox).where(EmailOutbox.status == "pending").order_by(EmailOutbox.id).limit(limit)).all()
    for row in rows:
        row.attempts += 1
        try:
            _send(row)
            row.status, row.sent_at, row.last_error = "sent", datetime.utcnow(), None
            if not settings.DEMO_MODE:
                row.body = "[body removed after sending]"
            sent += 1
        except Exception as e:  # noqa: BLE001 - any transport error is recorded
            row.last_error = str(e)[:250]
            row.status = "failed" if (isinstance(e, Undeliverable) or row.attempts >= settings.EMAIL_MAX_ATTEMPTS) else "pending"
            failed += 1
        db.commit()
    return {"sent": sent, "failed": failed}


def invitation_body(name: str, link: str, ttl_hours: int, role: str) -> str:
    return (f"Hello {name},\n\nAn account has been created for you on Acadeno AI (Student Success & Career Intelligence) ({role}).\n"
            f"Activate it and choose your own password here (single use, valid for {ttl_hours} hours):\n\n{link}\n\n"
            "If you were not expecting this message, ignore it - nothing happens until the link is used.\n")
