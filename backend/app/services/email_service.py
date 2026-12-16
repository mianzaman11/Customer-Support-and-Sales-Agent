"""Transactional email. Delivery runs in a Celery worker so requests never wait on SMTP."""

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class OutgoingEmail:
    to: str
    subject: str
    body: str


# When email is disabled (tests, local runs without SMTP) messages are kept here instead.
outbox: list[OutgoingEmail] = []


def deliver(to: str, subject: str, body: str) -> None:
    """Blocking SMTP send. Called only from the worker."""
    msg = EmailMessage()
    msg["From"] = settings.email_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_user and settings.smtp_password:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)


def send_email(to: str, subject: str, body: str) -> None:
    if not settings.email_enabled:
        outbox.append(OutgoingEmail(to, subject, body))
        logger.info("email captured (delivery disabled)", extra={"subject": subject})
        return
    from app.workers.email_tasks import send_email_task

    send_email_task.delay(to, subject, body)


def send_verification_email(to: str, token: str) -> None:
    link = f"{settings.frontend_url}/verify-email?token={token}"
    send_email(to, "Verify your email",
               f"Welcome! Confirm your email address by opening this link:\n\n{link}\n\n"
               f"The link expires in {settings.email_token_expire_hours} hours.")


def send_password_reset_email(to: str, token: str) -> None:
    link = f"{settings.frontend_url}/reset-password?token={token}"
    send_email(to, "Reset your password",
               f"Someone asked to reset the password for this account. If it was you, open:\n\n{link}\n\n"
               f"The link expires in {settings.password_reset_expire_minutes} minutes. "
               "If it was not you, ignore this email.")


def send_invitation_email(to: str, org_name: str, token: str) -> None:
    link = f"{settings.frontend_url}/accept-invite?token={token}"
    send_email(to, f"You're invited to {org_name}",
               f"You have been invited to join {org_name}. Accept the invitation here:\n\n{link}")
