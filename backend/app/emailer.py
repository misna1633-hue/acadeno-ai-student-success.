
"""E-mail outbox with retry.

Backends: console (development) and smtp.
Emails contain activation links, never passwords.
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
    """Address cannot receive email."""


def is_undeliverable(addr: str) -> bool:
    domain = (addr or "").rsplit("@", 1)[-1].strip().lower()
    return (
        not domain
        or domain in RESERVED_DOMAINS
        or domain.rsplit(".", 1)[-1] in RESERVED_TLDS
    )


def queue_email(
    db: Session,
    to: str,
    subject: str,
    body: str,
    kind: str = "invitation",
    invitation_id: int = None,
) -> EmailOutbox:
    row = EmailOutbox(
        to_email=to,
        subject=subject,
        body=body,
        kind=kind,
        invitation_id=invitation_id,
    )
    db.add(row)
    db.flush()
    log.info("Email queued: recipient=%s subject=%s", to, subject)
    return row


def _connect():
    """Connect to SMTP using SSL or STARTTLS."""
    if int(settings.SMTP_PORT) == 465:
        return smtplib.SMTP_SSL(
            settings.SMTP_HOST,
            int(settings.SMTP_PORT),
            timeout=20,
        )

    server = smtplib.SMTP(
        settings.SMTP_HOST,
        int(settings.SMTP_PORT),
        timeout=20,
    )
    server.ehlo()

    if server.has_extn("starttls"):
        server.starttls()
        server.ehlo()

    return server


def mail_status() -> dict:
    real = (
        settings.EMAIL_BACKEND == "smtp"
        and bool(settings.SMTP_HOST)
    )

    return {
        "backend": settings.EMAIL_BACKEND,
        "real": real,
        "from": settings.SMTP_FROM if real else None,
        "problem": (
            None
            if real
            else "SMTP configuration is incomplete"
        ),
    }


def send_test(to: str) -> None:
    """Send an immediate test email."""
    row = EmailOutbox(
        to_email=to,
        subject="Acadeno AI test email",
        body="This is a test email from Acadeno AI.",
    )

    if not mail_status()["real"]:
        raise RuntimeError("SMTP is not configured correctly.")

    _send(row)
    log.info("Test email sent successfully to %s", to)


def _send(row: EmailOutbox):
    if settings.EMAIL_BACKEND != "smtp":
        raise RuntimeError(
            "EMAIL_BACKEND is not configured for SMTP."
        )

    if is_undeliverable(row.to_email):
        raise Undeliverable(
            "Recipient address is a reserved demo/example address."
        )

    if not settings.SMTP_HOST:
        raise RuntimeError("SMTP_HOST is not configured.")

    if not settings.SMTP_FROM:
        raise RuntimeError("SMTP_FROM is not configured.")

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = row.to_email
    message["Subject"] = row.subject
    message.set_content(row.body)

    with _connect() as server:
        if settings.SMTP_USER:
            server.login(
                settings.SMTP_USER,
                settings.SMTP_PASSWORD,
            )

        server.send_message(message)


def deliver_pending(db: Session, limit: int = 100) -> dict:
    """Deliver pending emails and log every failure."""

    sent = 0
    failed = 0

    rows = db.scalars(
        select(EmailOutbox)
        .where(EmailOutbox.status == "pending")
        .order_by(EmailOutbox.id)
        .limit(limit)
    ).all()

    log.info("Email delivery started. Pending emails: %s", len(rows))

    for row in rows:
        row.attempts += 1

        try:
            _send(row)

            row.status = "sent"
            row.sent_at = datetime.utcnow()
            row.last_error = None

            if not settings.DEMO_MODE:
                row.body = "[body removed after sending]"

            sent += 1

            log.info(
                "Email successfully sent. ID=%s Recipient=%s",
                row.id,
                row.to_email,
            )

        except Exception as error:
            row.last_error = str(error)[:250]

            row.status = (
                "failed"
                if (
                    isinstance(error, Undeliverable)
                    or row.attempts >= settings.EMAIL_MAX_ATTEMPTS
                )
                else "pending"
            )

            failed += 1

            log.exception(
                "Email delivery failed. ID=%s Recipient=%s "
                "Attempt=%s Status=%s Error=%s",
                row.id,
                row.to_email,
                row.attempts,
                row.status,
                error,
            )

        finally:
            db.commit()

    result = {
        "sent": sent,
        "failed": failed,
    }

    log.info("Email delivery completed: %s", result)

    return result


def invitation_body(
    name: str,
    link: str,
    ttl_hours: int,
    role: str,
) -> str:
    return (
        f"Hello {name},\n\n"
        f"An account has been created for you on Acadeno AI "
        f"(Student Success & Career Intelligence) ({role}).\n"
        f"Activate your account and choose your password here "
        f"(single use, valid for {ttl_hours} hours):\n\n"
        f"{link}\n\n"
        "If you were not expecting this message, ignore it.\n"
    )
