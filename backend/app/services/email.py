"""Outbound email: interface, console (development) and SMTP backends, and message builders."""

import logging
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

import aiosmtplib

from app.core.config import Settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str


class EmailSender(Protocol):
    async def send(self, message: OutgoingEmail) -> None: ...


class ConsoleEmailSender:
    """Development only. Writes the whole message (including links) to the log.

    Settings validation refuses this backend in staging and production.
    """

    async def send(self, message: OutgoingEmail) -> None:
        log.info(
            "email (console backend)",
            extra={"to": message.to, "subject": message.subject, "body": message.text},
        )


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        if not settings.smtp_host:
            raise ValueError("SMTP_HOST is required when EMAIL_BACKEND=smtp")
        self._s = settings

    async def send(self, message: OutgoingEmail) -> None:
        mail = EmailMessage()
        mail["From"] = self._s.email_from
        mail["To"] = message.to
        mail["Subject"] = message.subject
        mail.set_content(message.text)
        await aiosmtplib.send(
            mail,
            hostname=self._s.smtp_host,
            port=self._s.smtp_port,
            username=self._s.smtp_username,
            password=self._s.smtp_password.get_secret_value() if self._s.smtp_password else None,
            start_tls=self._s.smtp_starttls,
            timeout=15,
        )


def build_email_sender(settings: Settings) -> EmailSender:
    return SmtpEmailSender(settings) if settings.email_backend == "smtp" else ConsoleEmailSender()


# ---- message builders ------------------------------------------------------------------------
def verification_email(settings: Settings, to: str, name: str, token: str) -> OutgoingEmail:
    link = f"{settings.frontend_url.rstrip('/')}/verify-email?token={token}"
    return OutgoingEmail(
        to=to,
        subject="Confirm your SpeakMaster AI email address",
        text=(
            f"Hi {name},\n\n"
            f"Please confirm your email address to finish setting up your account:\n\n{link}\n\n"
            f"This link works once and expires in {settings.email_token_hours} hours.\n"
            "If you did not create this account, you can ignore this message.\n"
        ),
    )


def password_reset_email(settings: Settings, to: str, token: str) -> OutgoingEmail:
    link = f"{settings.frontend_url.rstrip('/')}/reset-password?token={token}"
    return OutgoingEmail(
        to=to,
        subject="Reset your SpeakMaster AI password",
        text=(
            f"Someone asked to reset the password for this account.\n\nSet a new password:\n\n{link}\n\n"
            f"This link works once and expires in {settings.reset_token_minutes} minutes.\n"
            "If this was not you, you can ignore this message. Your password has not changed.\n"
        ),
    )


def already_registered_email(settings: Settings, to: str) -> OutgoingEmail:
    base = settings.frontend_url.rstrip("/")
    return OutgoingEmail(
        to=to,
        subject="You already have a SpeakMaster AI account",
        text=(
            "Someone tried to register with this email address, but an account already exists.\n\n"
            f"Log in: {base}/login\nForgot your password: {base}/forgot-password\n\n"
            "If this was not you, no action is needed.\n"
        ),
    )
