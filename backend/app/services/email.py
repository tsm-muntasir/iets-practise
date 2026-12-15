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
    reply_to: str | None = None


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
        if message.reply_to:
            mail["Reply-To"] = message.reply_to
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


def password_changed_email(settings: Settings, to: str) -> OutgoingEmail:
    base = settings.frontend_url.rstrip("/")
    return OutgoingEmail(
        to=to,
        subject="Your SpeakMaster AI password was changed",
        text=(
            "The password for your account was just changed, and other devices were logged out.\n\n"
            f"If this was not you, reset your password now: {base}/forgot-password\n"
        ),
    )


def deletion_requested_email(settings: Settings, to: str, token: str, days: int) -> OutgoingEmail:
    link = f"{settings.frontend_url.rstrip('/')}/cancel-deletion?token={token}"
    return OutgoingEmail(
        to=to,
        subject="Your SpeakMaster AI account is scheduled for deletion",
        text=(
            f"We received a request to delete your account. It will be permanently deleted in {days} days, "
            "and you have been logged out everywhere.\n\n"
            f"Changed your mind? Cancel the deletion any time before then:\n\n{link}\n\n"
            "If you did not make this request, cancel it with the link and then reset your password.\n"
        ),
    )


def contact_message_email(support: str, name: str, sender: str, message: str) -> OutgoingEmail:
    # User-supplied text goes in the body only. The subject is fixed, so it cannot inject headers.
    return OutgoingEmail(
        to=support,
        subject="New message from the SpeakMaster AI contact form",
        reply_to=sender,
        text=f"From: {name} <{sender}>\n\n{message}\n",
    )
