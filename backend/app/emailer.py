
"""Email outbox with retry.

Backends: console (development) and Gmail API.
Emails contain activation links, never passwords.
"""

import base64
import logging
import os
from datetime import datetime
from email.message import EmailMessage

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import EmailOutbox

log = logging.getLogger("emailer")

RESERVED_TLDS = {"demo", "test", "example", "invalid", "localhost", "local"}
RESERVED_DOMAINS = {"example.com", "example.org", "example.net"}

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.getenv("GOOGLE_REFRESH_TOKEN", "")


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


def _gmail_configured() -> bool:
    return bool(
        GOOGLE_CLIENT_ID
        and GOOGLE_CLIENT_SECRET
        and GOOGLE_REFRESH_TOKEN
        and settings.SMTP_FROM
    )


def _get_gmail_service():
    """Create an authenticated Gmail API service."""

    if not _gmail_configured():
        raise RuntimeError(
            "Gmail API configuration is incomplete. "
            "Check GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, "
            "GOOGLE_REFRESH_TOKEN and SMTP_FROM."
        )

    credentials = Credentials(
        token=None,
        refresh_token=GOOGLE_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=GOOGLE_CLIENT_ID,
        client_secret=GOOGLE_CLIENT_SECRET,
        scopes=["https://www.googleapis.com/auth/gmail.send"],
    )

    credentials.refresh(Request())

    return build(
        "gmail",
        "v1",
        credentials=credentials,
        cache_discovery=False,
    )


def mail_status() -> dict:
    real = (
        settings.EMAIL_BACKEND == "gmail"
        and _gmail_configured()
    )

    return {
        "backend": settings.EMAIL_BACKEND,
        "real": real,
        "from": settings.SMTP_FROM if real else None,
        "problem": (
            None
            if real
            else "Gmail API configuration is incomplete"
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
        raise RuntimeError("Gmail API is not configured correctly.")

    _send(row)
    log.info("Test email sent successfully to %s", to)


def _send(row: EmailOutbox):
    """Send an email using Gmail API."""

    if settings.EMAIL_BACKEND != "gmail":
        raise RuntimeError(
            "EMAIL_BACKEND must be set to gmail."
        )

    if is_undeliverable(row.to_email):
        raise Undeliverable(
            "Recipient address is a reserved demo/example address."
        )

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = row.to_email
    message["Subject"] = row.subject
    message.set_content(row.body)

    encoded_message = base64.urlsafe_b64encode(
        message.as_bytes()
    ).decode("utf-8")

    service = _get_gmail_service()

    service.users().messages().send(
        userId="me",
        body={"raw": encoded_message},
    ).execute()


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
